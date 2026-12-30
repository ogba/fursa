"""Read and save tenders: their details, their text, their file and their logo.

A tender is one JSON record. Its most important fields are:

    id         T-101 (practice), T-201 (real), or MY-1 (uploaded by you)
    document   the full text of the file. The agent reads this
    noted      requirements that the agent copied out of the text, if the document does not number them
"""

import json
from collections.abc import Callable

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..config import settings
from ..documents import file_reader, tender_details
from .tables import COMPANY_ID, File, Record, open_session

SHORTEST_QUOTE = 15  # characters. A shorter quote could match anywhere in a document

# ---- Read ---------------------------------------------------------------------


def get_tender(tender_id: str) -> dict:
    with open_session() as session:
        row = session.get(Record, tender_id)
    if not row or tender_id == COMPANY_ID:
        raise ValueError(f"There is no tender {tender_id}.")
    return row.data


def list_tenders() -> list[dict]:
    with open_session() as session:
        rows = session.scalars(select(Record).where(Record.id != COMPANY_ID).order_by(Record.id))
        return [row.data for row in rows]


def get_file(tender_id: str) -> File:
    with open_session() as session:
        return session.get(File, tender_id)


def get_logo(tender_id: str) -> bytes | None:
    with open_session() as session:
        logo = session.get(File, f"{tender_id}-logo")
        return logo.content if logo else None


def get_requirements(tender: dict) -> list[dict]:
    """The requirements that the document numbers itself, or the ones the agent noted.

    Example of the result: [{"id": "M1", "text": "A valid Commercial Registration.", "page": 2}]
    """
    numbered = tender_details.find_numbered_requirements(tender["document"])
    if numbered:
        return numbered
    return tender.get("noted", [])


# ---- Save ---------------------------------------------------------------------


def note_requirements(tender_id: str, quotes: list[str]) -> list[dict]:
    """Save the requirements that the agent copied out of a document.

    Most real tenders don't number their requirements. So the agent copies them, and we check
    that every copy is really in the document. The first list stays: every later analysis of
    this tender uses the same numbers.
    """
    document = get_tender(tender_id)["document"]
    noted = []
    for quote in quotes:
        page = tender_details.find_page(document, quote)
        if len(quote) < SHORTEST_QUOTE or not page:
            raise ValueError(
                f"These words are not in the document: {quote[:120]}. Copy the words exactly, from one place."
            )
        noted.append({"id": f"M{len(noted) + 1}", "text": " ".join(quote.split()), "page": page})

    with open_session() as session:
        row = session.get(Record, tender_id, with_for_update=True)
        if not get_requirements(row.data):
            row.data = row.data | {"noted": noted}
        return get_requirements(row.data)


def add_uploaded_tender(name: str, content: bytes, read_card_with_ai: Callable[[str], dict] | None = None) -> str:
    """Save an uploaded file as a new tender, and return its id, such as "MY-1".

    The "card" is the title, the agency and the dates that the screen shows. The agent does not
    use it: the agent reads the document itself. Simple rules guess the card first. If there is
    an AI model, it reads the card too, and we keep only what is really in the document.
    """
    # Step 1: Get the text out of the file
    title, text = file_reader.read_file(name, content)

    # Step 2: Find the details for the screen
    card = tender_details.guess_card(title, text)
    if read_card_with_ai:
        card = card | tender_details.keep_confirmed(read_card_with_ai(text), text)
    contract = tender_details.find_contract_terms(text)
    card = card | {"value": contract["value"], "months": contract["months"]}

    # Step 3: Give it the next number, and save it
    with open_session() as session:
        # Locking the company row lets one upload in at a time, so two files can't get the same number
        session.get(Record, COMPANY_ID, with_for_update=True)
        uploads = session.scalar(select(func.count()).where(Record.id.like("MY-%")))
        tender_id = f"MY-{uploads + 1}"
        _save_tender(session, card | {"id": tender_id}, name, content)
    return tender_id


def load_included_tenders(session: Session) -> None:
    """Save the tenders that come with the app: real ones and practice ones."""
    folder = settings().data_dir / "tenders"

    for card in json.loads((folder / "real.json").read_text()):
        file_name = card["source"].rsplit("/", 1)[1]
        content = (folder / "real" / f"{card['id']}.pdf").read_bytes()
        _save_tender(session, card | {"value": None, "months": None}, file_name, content)

    for card in json.loads((folder / "practice.json").read_text()):
        content = (folder / "practice" / f"{card['id']}.pdf").read_bytes()
        _save_tender(session, card | {"practice": True}, f"{card['reference']}.pdf", content)


def _save_tender(session: Session, card: dict, name: str, content: bytes) -> None:
    """Save the details, the text, the file and the logo of one tender."""
    _, text = file_reader.read_file(name, content)

    if "logo" not in card:
        logo = file_reader.read_logo(content)
        if logo:
            session.merge(File(id=f"{card['id']}-logo", name="logo.png", content=logo))
            card = card | {"logo": f"/api/tenders/{card['id']}/logo"}

    about_the_file = {
        "name": name,
        "size": len(content),
        "pages": text.count(file_reader.NEW_PAGE) + 1,
        "pdf": name.lower().endswith(".pdf"),
    }
    # merge() adds the row, or replaces it if it exists
    session.merge(Record(id=card["id"], data=card | {"document": text, "file": about_the_file}))
    session.merge(File(id=card["id"], name=name, content=content))
