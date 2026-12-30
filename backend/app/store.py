"""Read and change the tenders and the mock company.

Every tender is a real file. We take the text out of it once, and the agent works with that text.
A form feed character (\\f) marks where a new page starts.
"""

import json
import logging
import re
from collections.abc import Callable
from datetime import datetime
from functools import lru_cache
from io import BytesIO

from PIL import Image
from pypdf import PdfReader
from sqlalchemy import func, select

from .config import settings
from .db import File, Record, session

# "M3. ..." up to the end of the sentence. In a PDF, one sentence can take several lines.
REQUIREMENT = re.compile(r"^(M\d+)\. (.+?)(?=\nEvidence:|(?<=[.!?])\n|\nM\d+\.|\n\d+\. |\n- |\n\s*\n|\f|\Z)", re.MULTILINE | re.DOTALL)


def tender(tender_id: str) -> dict:
    with session() as s:
        row = s.get(Record, tender_id)
    if not row or tender_id == "company":
        raise ValueError(f"There is no tender {tender_id}.")
    return row.data


def tenders() -> list[dict]:
    with session() as s:
        return [r.data for r in s.scalars(select(Record).where(Record.id != "company").order_by(Record.id))]


def company() -> dict:
    with session() as s:
        return s.get(Record, "company").data


def set_available(kind: str, record_id: str, available: bool) -> dict:
    """Mark one person or partner as free or busy. The next analysis uses it."""
    with session() as s:
        row = s.get(Record, "company", with_for_update=True)
        if record_id not in [x["id"] for x in row.data[kind]]:
            raise ValueError(f"There is no {record_id} in our {kind}.")
        row.data = row.data | {kind: [x | {"available": available} if x["id"] == record_id else x for x in row.data[kind]]}
        return row.data


def set_money_rules(rules: dict) -> dict:
    """Change the percentages behind every price. The next analysis uses them."""
    if rules["target_margin_pct"] < rules["min_margin_pct"]:
        raise ValueError("The margin we aim for can't be below the lowest margin we accept.")
    with session() as s:
        row = s.get(Record, "company", with_for_update=True)
        row.data = row.data | {"finance": row.data["finance"] | rules}
        return row.data


def requirements(tender_data: dict) -> list[dict]:
    """The requirements, and the page each one is on: the ones the document numbers itself, or the ones the agent noted."""
    text = tender_data["document"]
    numbered = [{"id": m[1], "text": " ".join(m[2].split()), "page": text.count("\f", 0, m.start()) + 1} for m in REQUIREMENT.finditer(text)]
    return numbered or tender_data.get("noted", [])


def note_requirements(tender_id: str, quotes: list[str]) -> list[dict]:
    """Most real tenders don't number their requirements. The agent copies them out, and we check that every copy is in the file."""
    pages = [_squash(page) for page in tender(tender_id)["document"].split("\f")]
    whole, found = "".join(pages), []
    for quote in quotes:
        start = whole.find(_squash(quote))
        if len(_squash(quote)) < 15 or start < 0:
            raise ValueError(f"These words are not in the document: {quote[:120]}. Copy the words exactly, from one place.")
        page = next(n for n in range(1, len(pages) + 1) if start < len("".join(pages[:n])))
        found.append({"id": f"M{len(found) + 1}", "text": " ".join(quote.split()), "page": page})
    with session() as s:
        row = s.get(Record, tender_id, with_for_update=True)
        if requirements(row.data):
            raise ValueError("The requirements of this tender are already listed. Use those.")
        row.data = row.data | {"noted": found}
    return found


def _squash(text: str) -> str:
    """Without spaces and capitals, because a PDF breaks lines anywhere."""
    return "".join(text.split()).lower()


def contract(text: str) -> dict:
    """The contract lines of a document: value, months, team and other costs. A line that is missing is None."""
    def find(pattern: str) -> str | None:
        found = re.search(pattern, text, re.MULTILINE)
        return " ".join(found[1].split()) if found else None

    def number(pattern: str) -> int | None:
        found = find(pattern)
        return int(found.replace(",", "")) if found else None

    return {"value": number(r"^Contract value:?\s+SAR ([\d,]*\d)"), "months": number(r"^Duration:?\s+(\d+) months"),
            "team": find(r"^Team:?\s+(\d+ [A-Z][^\n]*(?:\n\d+ [A-Z][^\n]*)*)"), "other_costs": number(r"^Other costs:?\s+SAR ([\d,]*\d)") or 0}


# ---- Files --------------------------------------------------------------------

FIELDS = {"AI": ["artificial intelligence", "generative ai", " ai "], "Cybersecurity": ["security operations", "cybersecurity"],
          "Cloud": ["cloud"], "Data": ["dashboard", "data platform", "data warehouse"], "Software": ["app", "website", "system"]}


def file(tender_id: str) -> File:
    tender(tender_id)
    with session() as s:
        return s.get(File, tender_id)


def logo(tender_id: str) -> bytes | None:
    with session() as s:
        found = s.get(File, f"{tender_id}-logo")
        return found and found.content


@lru_cache(maxsize=16)  # reading a big PDF takes a second or two
def read_file(name: str, content: bytes) -> tuple[str, str]:
    """Get the title and the text out of a .pdf, .txt or .md file."""
    title = ""
    try:
        if name.lower().endswith(".pdf"):
            pdf = PdfReader(BytesIO(content))
            title = (pdf.metadata and pdf.metadata.title) or ""
            text = "\f".join(page.extract_text() + "\n" for page in pdf.pages)
        elif name.lower().endswith((".txt", ".md")):
            text = content.decode("utf-8-sig")
        else:
            raise ValueError("Please use a .pdf, .txt or .md file.")
    except ValueError:
        raise
    except Exception as error:
        raise ValueError("I can't open this file. It may be damaged or locked.") from error
    text = text.replace("\x00", "").replace("\r\n", "\n").strip()
    if len(text) < 100:
        raise ValueError("I can't find enough text in this file. A scanned picture does not work.")
    return title.replace("\x00", "").strip(), text


@lru_cache(maxsize=16)
def read_logo(content: bytes) -> bytes | None:
    """The logo of the organisation: the first picture on page 1 that has the shape of a logo."""
    try:
        for picture in PdfReader(BytesIO(content)).pages[0].images:
            image = picture.image
            if image and min(image.size) >= 100 and max(image.size) <= 5 * min(image.size):
                image = image.convert("RGBA")
                image.thumbnail((600, 600), Image.Resampling.LANCZOS)
                out = BytesIO()
                image.save(out, "PNG")
                return out.getvalue()
    except Exception:  # noqa: BLE001 - a strange picture must never stop an upload
        logging.getLogger("fursa").warning("could not read a logo from this file")
    return None


def _save(s, data: dict, name: str, content: bytes, text: str) -> None:
    before = s.get(Record, data["id"])
    if before and before.data["document"] == text and "noted" in before.data:
        data = data | {"noted": before.data["noted"]}  # earlier analyses point to these
    if "logo" not in data and (logo := read_logo(content)):
        s.merge(File(id=f"{data['id']}-logo", name="logo.png", content=logo))
        data = data | {"logo": f"/api/tenders/{data['id']}/logo"}
    data = data | {"document": text, "file": {"name": name, "size": len(content), "pages": text.count("\f") + 1, "pdf": name.lower().endswith(".pdf")}}
    s.merge(Record(id=data["id"], data=data))
    s.merge(File(id=data["id"], name=name, content=content))


def load_tenders(s) -> None:
    """Save every tender with its PDF file. The agent reads the file, not our list."""
    folder = settings().data_dir
    for t in json.loads((folder / "tenders.json").read_text()):
        if t.get("example"):
            continue
        content = (folder / "documents" / f"{t['id']}.pdf").read_bytes()
        card = {k: t[k] for k in ("id", "title", "title_ar", "agency", "agency_ar", "field", "value", "months", "closing", "short", "short_ar", "reference", "issued")} | {"practice": True, "logo": f"/logos/{t['logo']}.svg"}
        _save(s, card, f"{t['reference']}.pdf", content, read_file("x.pdf", content)[1])
    for t in json.loads((folder / "real_tenders.json").read_text()):
        content = (folder / "real" / f"{t['id']}.pdf").read_bytes()
        card = {"value": None, "months": None, "short": "", "short_ar": ""} | t  # these documents give no price
        _save(s, card, t["source"].rsplit("/", 1)[1], content, read_file("x.pdf", content)[1])


def _date(text: str) -> str | None:
    found = re.search(r"Closing date:?\s+(\d{4}-\d\d-\d\d|\d{1,2} [A-Z][a-z]+ \d{4})", text, re.IGNORECASE) or re.search(r"(\d\d/\d\d/\d{4}) Tender Closing Date", text)
    for pattern in ("%Y-%m-%d", "%d %B %Y", "%d/%m/%Y"):
        try:
            return datetime.strptime(found[1], pattern).date().isoformat() if found else None
        except ValueError:
            logging.getLogger("fursa").warning("could not read a logo from this file")
    return None


def _confirmed(card: dict, text: str) -> dict:
    """Keep only what is really in the document. A model can make mistakes."""
    whole, good = _squash(text), {}
    for key in ("title", "agency", "reference"):
        if card.get(key) and _squash(card[key]) in whole:
            good[key] = card[key][:120]
    for key in ("issued", "closing"):
        try:
            day = datetime.strptime(card.get(key) or "", "%Y-%m-%d")
        except ValueError:
            continue
        if re.search(rf"\b0?{day.day}\b", text) and str(day.year) in text:
            good[key] = day.date().isoformat()
    if card.get("field") in FIELDS:
        good["field"] = card["field"]
    return good


def add_tender(name: str, content: bytes, read_card: Callable[[str], dict] = lambda text: {}) -> str:
    """Save your own file as a new tender. The agent reads the details itself; these are only for the card.

    read_card is an AI model that finds the title, the agency and the dates. Without it, simple rules try.
    """
    title, text = read_file(name, content)
    lines = [line.strip(" #") for line in text.splitlines() if line.strip(" #\f") and "MOCK" not in line and not re.match(r"Page \d+|Public\b", line.strip())]
    named = re.search(r"^(.+?) Tender Name$", text, re.MULTILINE)
    title = (named[1] if named else title if len(title) > 8 else lines[0])[:120]
    agency = next((line for line in lines[:6] if line not in title and title not in line), "")[:120]
    lower, terms = f" {text.lower()} ", contract(text)
    data = {"title": title, "title_ar": title, "agency": agency, "agency_ar": agency, "own_file": True,
            "field": next((field for field, words in FIELDS.items() if any(w in lower for w in words)), "Software"),
            "value": terms["value"], "months": terms["months"], "closing": _date(text), "short": "Your own file.", "short_ar": "ملفك الخاص.", "reference": None, "issued": None}
    card = _confirmed(read_card(text), text)
    data |= card | {f"{key}_ar": card[key] for key in ("title", "agency") if key in card}
    with session() as s:
        s.get(Record, "company", with_for_update=True)  # one upload at a time, so two files can't get the same number
        number = s.scalar(select(func.count()).where(Record.id.like("MY-%"))) + 1
        _save(s, data | {"id": f"MY-{number}"}, name, content, text)
    return f"MY-{number}"
