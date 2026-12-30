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
REQUIREMENT_PATTERN = re.compile(
    r"^(M\d+)\. (.+?)(?=\nEvidence:|(?<=[.!?])\n|\nM\d+\.|\n\d+\. |\n- |\n\s*\n|\f|\Z)", re.MULTILINE | re.DOTALL
)

# Words that tell us the field of a tender. The first match wins.
KEYWORDS_BY_FIELD = {
    "AI": ["artificial intelligence", "generative ai", " ai "],
    "Cybersecurity": ["security operations", "cybersecurity"],
    "Cloud": ["cloud"],
    "Data": ["dashboard", "data platform", "data warehouse"],
    "Software": ["app", "website", "system"],
}
MAXIMUM_TITLE_LENGTH = 120  # characters


# ---- Requirements -------------------------------------------------------------


def find_numbered_requirements(document_text: str) -> list[dict]:
    """The requirements that the document numbers itself (M1, M2...), and the page each one is on.

    >>> find_numbered_requirements("M1. A valid Commercial Registration.")
    [{'id': 'M1', 'text': 'A valid Commercial Registration.', 'page': 1}]
    """
    requirements = []
    for match in REQUIREMENT_PATTERN.finditer(document_text):
        page = document_text.count(NEW_PAGE, 0, match.start()) + 1
        requirement_text = " ".join(match[2].split())
        requirements.append({"id": match[1], "text": requirement_text, "page": page})
    return requirements


def remove_spaces(text: str) -> str:
    """Small letters and no spaces. A PDF breaks lines anywhere, so we compare texts like this.

    >>> remove_spaces("Cloud  Services")
    'cloudservices'
    """
    return "".join(text.split()).lower()


def find_page_of_quote(document_text: str, quote: str) -> int | None:
    """The page where these exact words start, or None if they are not in the document."""
    pages = [remove_spaces(page) for page in document_text.split(NEW_PAGE)]
    quote_start_position = "".join(pages).find(remove_spaces(quote))
    if quote_start_position < 0:
        return None
    page_end_position = 0
    for page_number, page in enumerate(pages, start=1):
        page_end_position += len(page)
        if quote_start_position < page_end_position:
            return page_number
    return None


# ---- Contract terms -----------------------------------------------------------


def find_contract_terms(document_text: str) -> dict:
    """The value, the months, the team and other costs. A missing line gives None.

    >>> find_contract_terms("Contract value: SAR 900,000\\nDuration: 6 months\\nTeam: 2 AI Engineers")
    {'value': 900000, 'months': 6, 'team': '2 AI Engineers', 'other_costs': 0}
    """
    return {
        "value": _find_number(r"^Contract value:?\s+SAR ([\d,]*\d)", document_text),
        "months": _find_number(r"^Duration:?\s+(\d+) months", document_text),
        "team": _find_text(r"^Team:?\s+(\d+ [A-Z][^\n]*(?:\n\d+ [A-Z][^\n]*)*)", document_text),
        "other_costs": _find_number(r"^Other costs:?\s+SAR ([\d,]*\d)", document_text) or 0,
    }


def _find_text(pattern: str, document_text: str) -> str | None:
    match = re.search(pattern, document_text, re.MULTILINE)
    if not match:
        return None
    return " ".join(match[1].split())


def _find_number(pattern: str, document_text: str) -> int | None:
    number_text = _find_text(pattern, document_text)
    if not number_text:
        return None
    return int(number_text.replace(",", ""))


# ---- The card of an uploaded file: title, agency, field, dates ------------------


def guess_tender_card(title: str, document_text: str) -> dict:
    """Find the details of an uploaded file with simple rules. This works without an AI model."""
    document_lines = _list_useful_lines(document_text)

    title_field_match = re.search(r"^(.+?) Tender Name$", document_text, re.MULTILINE)
    if title_field_match:
        title = title_field_match[1]
    elif len(title) <= 8:  # "RFP" is not a useful title
        title = document_lines[0]

    # The agency is usually the first line near the top that is not the title
    agency = ""
    for line in document_lines[:6]:
        if line not in title and title not in line:
            agency = line
            break

    return {
        "title": title[:MAXIMUM_TITLE_LENGTH],
        "agency": agency[:MAXIMUM_TITLE_LENGTH],
        "field": _guess_field(document_text),
        "reference": None,
        "issued": None,
        "closing": _find_closing_date(document_text),
    }


def _list_useful_lines(document_text: str) -> list[str]:
    """The lines without empty ones, page numbers and our own "MOCK" label."""
    useful_lines = []
    for line in document_text.splitlines():
        line = line.strip(" #\f")
        if line and "MOCK" not in line and not re.match(r"Page \d+|Public\b", line):
            useful_lines.append(line)
    return useful_lines


def _guess_field(document_text: str) -> str:
    searchable_text = f" {document_text.lower()} "
    for field, keywords in KEYWORDS_BY_FIELD.items():
        for keyword in keywords:
            if keyword in searchable_text:
                return field
    return "Software"


def _find_closing_date(document_text: str) -> str | None:
    match = re.search(r"Closing date:?\s+(\d{4}-\d\d-\d\d|\d{1,2} [A-Z][a-z]+ \d{4})", document_text, re.IGNORECASE)
    if not match:
        match = re.search(r"(\d\d/\d\d/\d{4}) Tender Closing Date", document_text)
    if not match:
        return None
    for date_format in ("%Y-%m-%d", "%d %B %Y", "%d/%m/%Y"):
        parsed_date = _parse_date(match[1], date_format)
        if parsed_date:
            return parsed_date.date().isoformat()
    return None


def _parse_date(text: str, date_format: str = "%Y-%m-%d") -> datetime | None:
    try:
        return datetime.strptime(text, date_format)
    except ValueError:
        return None


def keep_confirmed_details(tender_card: dict, document_text: str) -> dict:
    """Keep only the details that are really in the document. An AI model can make mistakes.

    >>> keep_confirmed_details({"title": "Data Platform", "agency": "Wrong Office"}, "Tender for a Data Platform")
    {'title': 'Data Platform'}
    """
    confirmed_details = {}
    for detail_name in ("title", "agency", "reference"):
        detail_value = tender_card.get(detail_name)
        if detail_value and remove_spaces(detail_value) in remove_spaces(document_text):
            confirmed_details[detail_name] = detail_value[:MAXIMUM_TITLE_LENGTH]

    # A date can be written in many ways. We look for its day and its year.
    for detail_name in ("issued", "closing"):
        parsed_date = _parse_date(tender_card.get(detail_name) or "")
        if (
            parsed_date
            and re.search(rf"\b0?{parsed_date.day}\b", document_text)
            and str(parsed_date.year) in document_text
        ):
            confirmed_details[detail_name] = parsed_date.date().isoformat()

    if tender_card.get("field") in KEYWORDS_BY_FIELD:
        confirmed_details["field"] = tender_card["field"]
    return confirmed_details
