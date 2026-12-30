"""Read a tender document: its text, its logo, and the details we show on the screen.

A form feed character (\\f) in the text marks where a new page starts.
"""

import logging
import re
from datetime import datetime
from functools import lru_cache
from io import BytesIO

from PIL import Image
from pypdf import PdfReader

log = logging.getLogger("fursa")

# "M3. ..." up to the end of the sentence. In a PDF, one sentence can take several lines.
REQUIREMENT = re.compile(
    r"^(M\d+)\. (.+?)(?=\nEvidence:|(?<=[.!?])\n|\nM\d+\.|\n\d+\. |\n- |\n\s*\n|\f|\Z)", re.MULTILINE | re.DOTALL
)

# Words that tell us the field of a tender. The first match wins.
FIELDS = {
    "AI": ["artificial intelligence", "generative ai", " ai "],
    "Cybersecurity": ["security operations", "cybersecurity"],
    "Cloud": ["cloud"],
    "Data": ["dashboard", "data platform", "data warehouse"],
    "Software": ["app", "website", "system"],
}


# ---- The file -----------------------------------------------------------------


@lru_cache(maxsize=16)  # reading a big PDF takes a second or two
def read_file(name: str, content: bytes) -> tuple[str, str]:
    """Get the title and the text out of a .pdf, .txt or .md file."""
    name, title = name.lower(), ""
    if not name.endswith((".pdf", ".txt", ".md")):
        raise ValueError("Please use a .pdf, .txt or .md file.")
    try:
        if name.endswith(".pdf"):
            pdf = PdfReader(BytesIO(content))
            title = (pdf.metadata and pdf.metadata.title) or ""
            text = "\f".join(page.extract_text() + "\n" for page in pdf.pages)
        else:
            text = content.decode("utf-8-sig")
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
        log.warning("could not read a logo from this file")
    return None


# ---- What the document says ---------------------------------------------------


def numbered_requirements(text: str) -> list[dict]:
    """The requirements that the document numbers itself (M1, M2...), and the page each one is on."""
    return [
        {"id": found[1], "text": " ".join(found[2].split()), "page": text.count("\f", 0, found.start()) + 1}
        for found in REQUIREMENT.finditer(text)
    ]


def squash(text: str) -> str:
    """Without spaces and capitals, because a PDF breaks lines anywhere."""
    return "".join(text.split()).lower()


def find_page(text: str, quote: str) -> int | None:
    """The page where these exact words start, or None if they are not in the document."""
    pages = [squash(page) for page in text.split("\f")]
    start = "".join(pages).find(squash(quote))
    if start < 0:
        return None
    end = 0
    for number, page in enumerate(pages, 1):
        end += len(page)
        if start < end:
            return number
    return None


def contract(text: str) -> dict:
    """The contract lines of a document: value, months, team and other costs. A missing line is None."""

    def find(pattern: str) -> str | None:
        found = re.search(pattern, text, re.MULTILINE)
        return " ".join(found[1].split()) if found else None

    def number(pattern: str) -> int | None:
        found = find(pattern)
        return int(found.replace(",", "")) if found else None

    return {
        "value": number(r"^Contract value:?\s+SAR ([\d,]*\d)"),
        "months": number(r"^Duration:?\s+(\d+) months"),
        "team": find(r"^Team:?\s+(\d+ [A-Z][^\n]*(?:\n\d+ [A-Z][^\n]*)*)"),
        "other_costs": number(r"^Other costs:?\s+SAR ([\d,]*\d)") or 0,
    }


# ---- The card of a new file: title, agency, dates ------------------------------


def guess_card(title: str, text: str) -> dict:
    """Simple rules that find the details of a new file. They work without an AI model."""
    lines = [line.strip(" #\f") for line in text.splitlines()]
    lines = [line for line in lines if line and "MOCK" not in line and not re.match(r"Page \d+|Public\b", line)]
    named = re.search(r"^(.+?) Tender Name$", text, re.MULTILINE)
    if named:
        title = named[1]
    elif len(title) <= 8:  # "RFP" is not a useful title
        title = lines[0]
    agency = next((line for line in lines[:6] if line not in title and title not in line), "")
    return {
        "title": title[:120],
        "agency": agency[:120],
        "field": _guess_field(text),
        "reference": None,
        "issued": None,
        "closing": _closing_date(text),
    }


def _guess_field(text: str) -> str:
    text = f" {text.lower()} "
    for field, words in FIELDS.items():
        if any(word in text for word in words):
            return field
    return "Software"


def _closing_date(text: str) -> str | None:
    found = re.search(
        r"Closing date:?\s+(\d{4}-\d\d-\d\d|\d{1,2} [A-Z][a-z]+ \d{4})", text, re.IGNORECASE
    ) or re.search(r"(\d\d/\d\d/\d{4}) Tender Closing Date", text)
    if found:
        for pattern in ("%Y-%m-%d", "%d %B %Y", "%d/%m/%Y"):
            if day := _day(found[1], pattern):
                return day.date().isoformat()
    return None


def _day(text: str, pattern: str = "%Y-%m-%d") -> datetime | None:
    try:
        return datetime.strptime(text, pattern)
    except ValueError:
        return None


def confirmed(card: dict, text: str) -> dict:
    """Keep only what is really in the document. A model can make mistakes."""
    good = {}
    for key in ("title", "agency", "reference"):
        if card.get(key) and squash(card[key]) in squash(text):
            good[key] = card[key][:120]
    for key in ("issued", "closing"):
        day = _day(card.get(key) or "")
        if day and re.search(rf"\b0?{day.day}\b", text) and str(day.year) in text:
            good[key] = day.date().isoformat()
    if card.get("field") in FIELDS:
        good["field"] = card["field"]
    return good
