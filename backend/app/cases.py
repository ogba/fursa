"""Freeze everything an assessment is based on, so an old decision can always be explained."""

import re

from fastapi import HTTPException
from sqlalchemy import select

from . import company as companies
from . import ml, rag
from .db import Tender, TenderDocument, session

REQUIREMENT = re.compile(r"^(M\d+)\.\s+(.+)$", re.MULTILINE)


def number_lines(text: str, start: int) -> str:
    """Give each line of an uploaded requirement its own number, unless it has one."""
    if REQUIREMENT.search(text):
        return text
    lines = [re.sub(r"^[-•*\d.)\s]+", "", line).strip() for line in text.splitlines()]
    return "\n".join(f"M{n}. {line}" for n, line in enumerate(filter(None, lines), start))


def requirements_in(documents: list[dict]) -> list[dict]:
    found = {}
    for document in documents:
        for number, text in REQUIREMENT.findall(document["text"]):
            found[number] = {"id": number, "text": text.strip(), "from": document["title"]}
    return list(found.values())


def build(ref: str, changes: companies.Changes) -> dict:
    with session() as s:
        tender = s.get(Tender, ref)
        if not tender:
            raise HTTPException(404, "I can't find that tender.")
        documents = [
            {"title": d.title, "source": d.source, "text": d.text}
            for d in s.scalars(select(TenderDocument).where(TenderDocument.tender_ref == ref).order_by(TenderDocument.id))
        ]
    if changes.extra_requirement.strip():
        numbers = [int(r["id"][1:]) for r in requirements_in(documents)]
        text = number_lines(changes.extra_requirement, max(numbers, default=0) + 1)
        documents.append({"title": "Added requirement", "source": "what-if", "text": text})
    return {
        "tender": {
            "ref": tender.ref, "title": tender.title, "agency": tender.agency, "activity": tender.activity,
            "type": tender.type, "sector": tender.sector, "published": tender.published.isoformat(),
        },
        "regime": rag.regime_for(tender.published),
        "documents": documents,
        "requirements": requirements_in(documents),
        "company": companies.with_changes(companies.load(), changes),
        "model": ml.VERSION,
    }
