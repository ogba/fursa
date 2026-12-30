"""Find details in the text of a tender: requirements, contract terms, title and dates.

There is no AI here. These are simple text rules (regular expressions). They serve three users:

    the screen           shows the title, the agency and the dates
    the built-in rules   need the contract value, the months and the team
    the checks           make sure that words from an AI model are really in the document
"""

import re
from datetime import datetime

from .file_reader import NEW_PAGE

# A line that starts with "M3. ", up to the end of the sentence.
# In a PDF, one sentence can take several lines. So we read on until something else starts:
# "Evidence:", the next requirement, a numbered line, a list, an empty line, or a new page.
REQUIREMENT = re.compile(
    r"^(M\d+)\. (.+?)(?=\nEvidence:|(?<=[.!?])\n|\nM\d+\.|\n\d+\. |\n- |\n\s*\n|\f|\Z)", re.MULTILINE | re.DOTALL
)

# Words that tell us the field of a tender. The first match wins.
WORDS_FOR_EACH_FIELD = {
    "AI": ["artificial intelligence", "generative ai", " ai "],
    "Cybersecurity": ["security operations", "cybersecurity"],
    "Cloud": ["cloud"],
    "Data": ["dashboard", "data platform", "data warehouse"],
    "Software": ["app", "website", "system"],
}
LONGEST_TITLE = 120  # characters


# ---- Requirements -------------------------------------------------------------


def find_numbered_requirements(text: str) -> list[dict]:
    """The requirements that the document numbers itself (M1, M2...), and the page each one is on.

    >>> find_numbered_requirements("M1. A valid Commercial Registration.")
    [{'id': 'M1', 'text': 'A valid Commercial Registration.', 'page': 1}]
    """
    requirements = []
    for match in REQUIREMENT.finditer(text):
        page = text.count(NEW_PAGE, 0, match.start()) + 1
        on_one_line = " ".join(match[2].split())
        requirements.append({"id": match[1], "text": on_one_line, "page": page})
    return requirements


def without_spaces(text: str) -> str:
    """Small letters and no spaces. A PDF breaks lines anywhere, so we compare texts like this.

    >>> without_spaces("Cloud  Services")
    'cloudservices'
    """
    return "".join(text.split()).lower()


def find_page(text: str, quote: str) -> int | None:
    """The page where these exact words start, or None if they are not in the document."""
    pages = [without_spaces(page) for page in text.split(NEW_PAGE)]
    quote_start = "".join(pages).find(without_spaces(quote))
    if quote_start < 0:
        return None
    page_end = 0
    for page_number, page in enumerate(pages, start=1):
        page_end += len(page)
        if quote_start < page_end:
            return page_number
    return None


# ---- Contract terms -----------------------------------------------------------


def find_contract_terms(text: str) -> dict:
    """The value, the months, the team and other costs. A missing line gives None.

    >>> find_contract_terms("Contract value: SAR 900,000\\nDuration: 6 months\\nTeam: 2 AI Engineers")
    {'value': 900000, 'months': 6, 'team': '2 AI Engineers', 'other_costs': 0}
    """
    return {
        "value": _find_number(r"^Contract value:?\s+SAR ([\d,]*\d)", text),
        "months": _find_number(r"^Duration:?\s+(\d+) months", text),
        "team": _find_text(r"^Team:?\s+(\d+ [A-Z][^\n]*(?:\n\d+ [A-Z][^\n]*)*)", text),
        "other_costs": _find_number(r"^Other costs:?\s+SAR ([\d,]*\d)", text) or 0,
    }


def _find_text(pattern: str, text: str) -> str | None:
    match = re.search(pattern, text, re.MULTILINE)
    if not match:
        return None
    return " ".join(match[1].split())


def _find_number(pattern: str, text: str) -> int | None:
    found = _find_text(pattern, text)
    if not found:
        return None
    return int(found.replace(",", ""))


# ---- The card of an uploaded file: title, agency, field, dates ------------------


def guess_card(title: str, text: str) -> dict:
    """Find the details of an uploaded file with simple rules. This works without an AI model."""
    lines = _useful_lines(text)

    title_in_a_form = re.search(r"^(.+?) Tender Name$", text, re.MULTILINE)
    if title_in_a_form:
        title = title_in_a_form[1]
    elif len(title) <= 8:  # "RFP" is not a useful title
        title = lines[0]

    # The agency is usually the first line near the top that is not the title
    agency = ""
    for line in lines[:6]:
        if line not in title and title not in line:
            agency = line
            break

    return {
        "title": title[:LONGEST_TITLE],
        "agency": agency[:LONGEST_TITLE],
        "field": _guess_field(text),
        "reference": None,
        "issued": None,
        "closing": _find_closing_date(text),
    }


def _useful_lines(text: str) -> list[str]:
    """The lines without empty ones, page numbers and our own "MOCK" label."""
    useful = []
    for line in text.splitlines():
        line = line.strip(" #\f")
        if line and "MOCK" not in line and not re.match(r"Page \d+|Public\b", line):
            useful.append(line)
    return useful


def _guess_field(text: str) -> str:
    text = f" {text.lower()} "
    for field, words in WORDS_FOR_EACH_FIELD.items():
        for word in words:
            if word in text:
                return field
    return "Software"


def _find_closing_date(text: str) -> str | None:
    match = re.search(r"Closing date:?\s+(\d{4}-\d\d-\d\d|\d{1,2} [A-Z][a-z]+ \d{4})", text, re.IGNORECASE)
    if not match:
        match = re.search(r"(\d\d/\d\d/\d{4}) Tender Closing Date", text)
    if not match:
        return None
    for date_format in ("%Y-%m-%d", "%d %B %Y", "%d/%m/%Y"):
        day = _parse_date(match[1], date_format)
        if day:
            return day.date().isoformat()
    return None


def _parse_date(text: str, date_format: str = "%Y-%m-%d") -> datetime | None:
    try:
        return datetime.strptime(text, date_format)
    except ValueError:
        return None


def keep_confirmed(card: dict, text: str) -> dict:
    """Keep only the details that are really in the document. An AI model can make mistakes.

    >>> keep_confirmed({"title": "Data Platform", "agency": "Wrong Office"}, "Tender for a Data Platform")
    {'title': 'Data Platform'}
    """
    confirmed = {}
    for key in ("title", "agency", "reference"):
        value = card.get(key)
        if value and without_spaces(value) in without_spaces(text):
            confirmed[key] = value[:LONGEST_TITLE]

    # A date can be written in many ways. We look for its day and its year.
    for key in ("issued", "closing"):
        day = _parse_date(card.get(key) or "")
        if day and re.search(rf"\b0?{day.day}\b", text) and str(day.year) in text:
            confirmed[key] = day.date().isoformat()

    if card.get("field") in WORDS_FOR_EACH_FIELD:
        confirmed["field"] = card["field"]
    return confirmed
