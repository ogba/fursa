"""Read and change the mock tenders and the mock company."""

import re
from io import BytesIO

from pypdf import PdfReader
from sqlalchemy import func, select

from .db import Record, session

REQUIREMENT = re.compile(r"^(M\d+)\. (.+)$", re.MULTILINE)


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


def requirements(tender_data: dict) -> list[dict]:
    return [{"id": number, "text": text.strip()} for number, text in REQUIREMENT.findall(tender_data["document"])]


# ---- Your own file ------------------------------------------------------------

FIELDS = {"AI": ["artificial intelligence", "generative ai", " ai "], "Cybersecurity": ["security operations", "cybersecurity"],
          "Cloud": ["cloud"], "Data": ["dashboard", "data platform", "data warehouse"], "Software": ["app", "website", "system"]}


def read_file(name: str, content: bytes) -> str:
    """Get the text out of a .txt, .md or .pdf file."""
    try:
        if name.lower().endswith(".pdf"):
            text = "\n".join(page.extract_text() for page in PdfReader(BytesIO(content)).pages)
        elif name.lower().endswith((".txt", ".md")):
            text = content.decode("utf-8-sig")
        else:
            raise ValueError("Please use a .txt, .md or .pdf file.")
    except ValueError:
        raise
    except Exception as error:
        raise ValueError("I can't open this file. It may be damaged or locked.") from error
    text = text.replace("\x00", "").replace("\r\n", "\n").strip()
    if len(text) < 100:
        raise ValueError("I can't find enough text in this file. A scanned picture does not work.")
    return text


def add_tender(text: str) -> str:
    """Save your document as a new tender. The agent reads the details itself; these are only for the card."""
    lines = [line.strip(" #") for line in text.splitlines() if line.strip() and "MOCK" not in line]
    value, months, closing = (re.search(p, text) for p in (r"Contract value: SAR ([\d,]+)", r"Duration: (\d+) months", r"Closing date: (\d{4}-\d\d-\d\d)"))
    lower = f" {text.lower()} "
    title, agency = lines[0][:120], lines[1][:120] if len(lines) > 1 else ""
    data = {
        "title": title, "title_ar": title, "agency": agency, "agency_ar": agency, "own_file": True,
        "field": next((field for field, words in FIELDS.items() if any(w in lower for w in words)), "Software"),
        "value": int(value[1].replace(",", "")) if value else None, "months": int(months[1]) if months else None,
        "closing": closing[1] if closing else None, "short": "Your own file.", "short_ar": "ملفك الخاص.", "document": text,
    }
    with session() as s:
        s.get(Record, "company", with_for_update=True)  # one upload at a time, so two files can't get the same number
        number = s.scalar(select(func.count()).where(Record.id.like("MY-%"))) + 1
        s.add(Record(id=f"MY-{number}", data={"id": f"MY-{number}"} | data))
    return f"MY-{number}"
