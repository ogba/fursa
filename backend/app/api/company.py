"""Our company: people, partners and money rules."""

from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from .. import setup
from ..database import company_store

router = APIRouter()


class AvailabilityRequest(BaseModel):
    available: bool


class MoneyRulesRequest(BaseModel):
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
def update_money_rules(request_body: MoneyRulesRequest) -> dict:
    try:
        return company_store.update_money_rules(request_body.model_dump())
    except ValueError as error:
        raise HTTPException(422, str(error)) from error


@router.put("/company/{kind}/{record_id}")
def set_availability(kind: Literal["employees", "partners"], record_id: str, request_body: AvailabilityRequest) -> dict:
    """Mark one person or partner as free or busy."""
    try:
        return company_store.set_availability(kind, record_id, request_body.available)
    except ValueError as error:
        raise HTTPException(404, str(error)) from error


@router.post("/reset")
def reset() -> dict:
    """Delete all evaluations and uploads, and start fresh."""
    try:
        setup.reset()
    except RuntimeError as error:
        raise HTTPException(409, str(error)) from error
    return {"ok": True}
