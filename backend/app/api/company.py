"""Our company: people, partners and money rules."""

from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from .. import setup
from ..database import company_store

router = APIRouter()


class Available(BaseModel):
    available: bool


class MoneyRules(BaseModel):
    """All in percent. The limits keep partner + guarantee + margin below 100% of the price."""

    overhead_pct: float = Field(ge=0, le=100)
    contingency_pct: float = Field(ge=0, le=50)
    guarantee_pct: float = Field(ge=0, le=10)
    min_margin_pct: float = Field(ge=0, le=45)
    target_margin_pct: float = Field(ge=0, le=45)


@router.get("/company")
def get_company() -> dict:
    return company_store.get_company()


@router.put("/company/finance")
def set_money_rules(body: MoneyRules) -> dict:
    try:
        return company_store.set_money_rules(body.model_dump())
    except ValueError as error:
        raise HTTPException(422, str(error)) from error


@router.put("/company/{kind}/{record_id}")
def set_available(kind: Literal["employees", "partners"], record_id: str, body: Available) -> dict:
    """Mark one person or partner as free or busy."""
    try:
        return company_store.set_available(kind, record_id, body.available)
    except ValueError as error:
        raise HTTPException(404, str(error)) from error


@router.post("/reset")
def reset() -> dict:
    """Delete all runs and uploads, and start fresh."""
    try:
        setup.reset()
    except RuntimeError as error:
        raise HTTPException(409, str(error)) from error
    return {"ok": True}
