"""Read and save tenders: their details, their text, their file and their logo.

A tender is one JSON record. Its most important fields are:

    id         T-101 (practice), T-201 (real), or MY-1 (uploaded by you)
    document   the full text of the file. The agent reads this
    noted      requirements that the agent copied out of the text, if the document does not number them

A tender id that does not exist gives a ValueError. The API turns it into the answer 404.
"""

import json

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..config import settings
from ..documents import file_reader, tender_details
from .tables import COMPANY_ID, Record, StoredFile, open_session

MINIMUM_QUOTE_LENGTH = 15  # characters. A shorter quote could match anywhere in a document

# ---- Read ---------------------------------------------------------------------


def get_tender(tender_id: str) -> dict:
    """One tender with all its details and its text."""
    with open_session() as session:
        tender_record = session.get(Record, tender_id)
    if not tender_record or tender_id == COMPANY_ID:  # our company is in the same table, but it is no tender
        raise ValueError(f"There is no tender {tender_id}.")
    return tender_record.data


def list_tenders() -> list[dict]:
    """Every tender, in the order of the ids."""
    with open_session() as session:
        tender_records = session.scalars(select(Record).where(Record.id != COMPANY_ID).order_by(Record.id))
        return [tender_record.data for tender_record in tender_records]


def get_tender_file(tender_id: str) -> StoredFile:
    """The original file: its name and its bytes."""
    with open_session() as session:
        return session.get(StoredFile, tender_id)


def get_tender_logo(tender_id: str) -> bytes | None:
    """The logo as a PNG, or None if we found none."""
    with open_session() as session:
        logo = session.get(StoredFile, f"{tender_id}-logo")
    if not logo:
        return None
    return logo.content


def get_requirements(tender: dict) -> list[dict]:
    """The requirements that the document numbers itself, or the ones the agent noted.

    Example of the result: [{"id": "M1", "text": "A valid Commercial Registration.", "page": 2}]
    """
    numbered_requirements = tender_details.find_numbered_requirements(tender["document"])
    if numbered_requirements:
        return numbered_requirements
    return tender.get("noted", [])


# ---- Save ---------------------------------------------------------------------


def save_noted_requirements(tender_id: str, quotes: list[str]) -> list[dict]:
    """Save the requirements that the agent copied out of a document.

    Most real tenders don't number their requirements. So the agent copies them, and we check
    that every copy is really in the document. The first list stays: every later analysis of
    this tender uses the same numbers.
    """
    # Step 1: Check every quote, and give it a number and its page
    document = get_tender(tender_id)["document"]
    noted_requirements = []
    for quote in quotes:
        page_number = tender_details.find_page_of_quote(document, quote)
        if len(quote) < MINIMUM_QUOTE_LENGTH or not page_number:
            raise ValueError(
                f"These words are not in the document: {quote[:120]}. Copy the words exactly, from one place."
            )
        requirement_id = f"M{len(noted_requirements) + 1}"
        text_on_one_line = " ".join(quote.split())
        noted_requirements.append({"id": requirement_id, "text": text_on_one_line, "page": page_number})

    # Step 2: Save them, if this tender has no requirements yet
    with open_session() as session:
        tender_record = session.get(Record, tender_id, with_for_update=True)
        if not get_requirements(tender_record.data):
            tender_record.data = tender_record.data | {"noted": noted_requirements}
        return get_requirements(tender_record.data)


def add_uploaded_tender(file_name: str, content: bytes, card_from_ai: dict | None = None) -> str:
    """Save an uploaded file as a new tender, and return its id, such as "MY-1".

    The "card" is the title, the agency and the dates that the screen shows. The agent does not
    use it: the agent reads the document itself. Simple rules guess the card first. If there is
    an AI model, it reads the card too, and we keep only what is really in the document.
    """
    # Step 1: Get the text out of the file
    file_title, document_text = file_reader.read_tender_file(file_name, content)

    # Step 2: Find the details for the screen
    tender_card = tender_details.guess_tender_card(file_title, document_text)
    if card_from_ai:
        confirmed_details = tender_details.keep_confirmed_details(card_from_ai, document_text)
        tender_card = tender_card | confirmed_details  # the confirmed details replace the guesses
    contract_terms = tender_details.find_contract_terms(document_text)
    tender_card["value"] = contract_terms["value"]
    tender_card["months"] = contract_terms["months"]

    # Step 3: Give it the next number, and save it
    with open_session() as session:
        # Locking the company row lets one upload in at a time, so two files can't get the same number
        session.get(Record, COMPANY_ID, with_for_update=True)
        uploaded_tender_count = session.scalar(select(func.count()).where(Record.id.like("MY-%")))
        tender_id = f"MY-{uploaded_tender_count + 1}"
        _save_tender(session, tender_card | {"id": tender_id}, file_name, content)
    return tender_id


def load_included_tenders(session: Session) -> None:
    """Save the tenders that come with the app: real ones and practice ones. setup.reset() uses this."""
    tenders_folder = settings().data_dir / "tenders"

    for tender_card in json.loads((tenders_folder / "real.json").read_text()):
        file_name = tender_card["source"].rsplit("/", 1)[1]
        content = (tenders_folder / "real" / f"{tender_card['id']}.pdf").read_bytes()
        _save_tender(session, tender_card | {"value": None, "months": None}, file_name, content)

    update_practice_tenders(session)


def update_practice_tenders(session: Session) -> None:
    """Save the practice tenders that are new, or that changed in the data folder. Evaluations and uploads stay."""
    tenders_folder = settings().data_dir / "tenders"
    for tender_card in json.loads((tenders_folder / "practice.json").read_text()):
        content = (tenders_folder / "practice" / f"{tender_card['id']}.pdf").read_bytes()
        tender_card = tender_card | {"practice": True}
        saved_tender = session.get(Record, tender_card["id"])
        saved_file = session.get(StoredFile, tender_card["id"])
        file_is_saved = saved_file is not None and saved_file.content == content
        # "data | card" changes nothing when every detail of the card is already saved
        card_is_saved = saved_tender is not None and saved_tender.data | tender_card == saved_tender.data
        if not (file_is_saved and card_is_saved):
            _save_tender(session, tender_card, f"{tender_card['reference']}.pdf", content)


def _save_tender(session: Session, tender_card: dict, file_name: str, content: bytes) -> None:
    """Save the details, the text, the file and the logo of one tender."""
    _, document_text = file_reader.read_tender_file(file_name, content)

    # Our own list names a logo for some tenders. For the others, we look for one in the file
    if "logo" not in tender_card:
        logo = file_reader.read_logo(content)
        if logo:
            session.merge(StoredFile(id=f"{tender_card['id']}-logo", name="logo.png", content=logo))
            tender_card = tender_card | {"logo": f"/api/tenders/{tender_card['id']}/logo"}

    file_details = {
        "name": file_name,
        "size": len(content),
        "pages": document_text.count(file_reader.NEW_PAGE) + 1,
        "pdf": file_name.lower().endswith(".pdf"),
    }
    # merge() adds the row, or replaces it if it exists
    session.merge(Record(id=tender_card["id"], data=tender_card | {"document": document_text, "file": file_details}))
    session.merge(StoredFile(id=tender_card["id"], name=file_name, content=content))
