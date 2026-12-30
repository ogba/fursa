"""The tenders and our company, in PostgreSQL."""

import json

from sqlalchemy import func, select

from . import documents
from .config import settings
from .db import File, Record, session

# ---- Tenders ------------------------------------------------------------------


def tender(tender_id: str) -> dict:
    with session() as s:
        row = s.get(Record, tender_id)
    if not row or tender_id == "company":
        raise ValueError(f"There is no tender {tender_id}.")
    return row.data


def tenders() -> list[dict]:
    with session() as s:
        return [r.data for r in s.scalars(select(Record).where(Record.id != "company").order_by(Record.id))]


def file(tender_id: str) -> File:
    tender(tender_id)
    with session() as s:
        return s.get(File, tender_id)


def logo(tender_id: str) -> bytes | None:
    with session() as s:
        found = s.get(File, f"{tender_id}-logo")
        return found.content if found else None


def requirements(tender_data: dict) -> list[dict]:
    """The ones the document numbers itself, or the ones the agent noted."""
    return documents.numbered_requirements(tender_data["document"]) or tender_data.get("noted", [])


def note_requirements(tender_id: str, quotes: list[str]) -> list[dict]:
    """Most real tenders don't number their requirements. The agent copies them out, and we check every copy.

    The first list stays, so every analysis of a tender uses the same numbers.
    """
    text, found = tender(tender_id)["document"], []
    for quote in quotes:
        page = documents.find_page(text, quote)
        if len(quote) < 15 or not page:
            raise ValueError(
                f"These words are not in the document: {quote[:120]}. Copy the words exactly, from one place."
            )
        found.append({"id": f"M{len(found) + 1}", "text": " ".join(quote.split()), "page": page})
    with session() as s:
        row = s.get(Record, tender_id, with_for_update=True)
        if not requirements(row.data):
            row.data = row.data | {"noted": found}
        return requirements(row.data)


def add_tender(name: str, content: bytes, read_card=None) -> str:
    """Save your own file as a new tender. The agent reads the document itself; these details are for the screen.

    read_card is an AI model that finds the title, the agency and the dates. Without it, simple rules try.
    """
    title, text = documents.read_file(name, content)
    card = documents.guess_card(title, text)
    if read_card:
        card |= documents.confirmed(read_card(text), text)
    terms = documents.contract(text)
    card |= {"value": terms["value"], "months": terms["months"]}
    with session() as s:
        s.get(Record, "company", with_for_update=True)  # one upload at a time, so two files can't get the same number
        number = s.scalar(select(func.count()).where(Record.id.like("MY-%"))) + 1
        _save(s, card | {"id": f"MY-{number}"}, name, content)
    return f"MY-{number}"


def load_tenders(s) -> None:
    """Save the tenders that come with the app. The agent reads the PDF files, not our lists."""
    folder = settings().data_dir
    for card in json.loads((folder / "real_tenders.json").read_text()):
        name = card["source"].rsplit("/", 1)[1]
        _save(s, card | {"value": None, "months": None}, name, (folder / "real" / f"{card['id']}.pdf").read_bytes())
    for card in json.loads((folder / "practice_tenders.json").read_text()):
        content = (folder / "practice" / f"{card['id']}.pdf").read_bytes()
        _save(s, card | {"practice": True}, f"{card['reference']}.pdf", content)


def _save(s, card: dict, name: str, content: bytes) -> None:
    _, text = documents.read_file(name, content)
    if "logo" not in card and (picture := documents.read_logo(content)):
        s.merge(File(id=f"{card['id']}-logo", name="logo.png", content=picture))
        card = card | {"logo": f"/api/tenders/{card['id']}/logo"}
    about = {"name": name, "size": len(content), "pages": text.count("\f") + 1, "pdf": name.lower().endswith(".pdf")}
    s.merge(Record(id=card["id"], data=card | {"document": text, "file": about}))
    s.merge(File(id=card["id"], name=name, content=content))


# ---- Our company ----------------------------------------------------------------


def company() -> dict:
    with session() as s:
        return s.get(Record, "company").data


def known_certificates() -> list[str]:
    """Every certificate that we or a partner have."""
    ours = company()
    names = {c["name"] for c in ours["certifications"]}
    for partner in ours["partners"]:
        names.update(partner["certifications"])
    return sorted(names)


def set_available(kind: str, record_id: str, available: bool) -> dict:
    """Mark one person or partner as free or busy. The next analysis uses it."""
    with session() as s:
        row = s.get(Record, "company", with_for_update=True)
        if record_id not in [x["id"] for x in row.data[kind]]:
            raise ValueError(f"There is no {record_id} in our {kind}.")
        changed = [x | {"available": available} if x["id"] == record_id else x for x in row.data[kind]]
        row.data = row.data | {kind: changed}
        return row.data


def set_money_rules(rules: dict) -> dict:
    """Change the percentages behind every price. The next analysis uses them."""
    if rules["target_margin_pct"] < rules["min_margin_pct"]:
        raise ValueError("The margin we aim for can't be below the lowest margin we accept.")
    with session() as s:
        row = s.get(Record, "company", with_for_update=True)
        row.data = row.data | {"finance": row.data["finance"] | rules}
        return row.data
