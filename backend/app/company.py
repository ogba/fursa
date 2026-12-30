"""The company's own facts. Everything here is fictional and can be edited in the app."""

import copy
from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select

from .db import CompanyRecord, session


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Profile(Strict):
    name: str = Field(min_length=1)
    city: str
    about: str
    services: list[str]
    sectors: list[str]


class DeliveryOption(Strict):
    id: str
    name: str
    labour_factor: float = Field(gt=0, le=2)


class Finance(Strict):
    overhead_pct: float = Field(ge=0, le=100)
    contingency_pct: float = Field(ge=0, le=100)
    guarantee_pct: float = Field(ge=0, le=20)
    min_margin_pct: float = Field(ge=0, le=90)
    cost_increase_pct: float = Field(ge=-50, le=200, default=0)
    delivery_options: list[DeliveryOption]


class Employee(Strict):
    id: str
    name: str = Field(min_length=1)
    role: str = Field(min_length=1)
    skills: list[str]
    monthly_cost: float = Field(ge=0)
    available: bool


class Certification(Strict):
    id: str
    name: str = Field(min_length=1)
    valid_until: date


class Project(Strict):
    id: str
    name: str = Field(min_length=1)
    fields: list[str]
    year: int
    value: float = Field(ge=0)
    completed: bool


class Partner(Strict):
    id: str
    name: str = Field(min_length=1)
    certifications: list[str]
    team: dict[str, int]
    share_pct: float = Field(gt=0, le=100)
    available: bool
    note: str = ""


KINDS: dict[str, type[Strict]] = {
    "profile": Profile, "finance": Finance, "employees": Employee,
    "certifications": Certification, "projects": Project, "partners": Partner,
}
SINGLE = ("profile", "finance")


class Changes(Strict):
    """What-if changes for one assessment. The saved company data stays as it is."""

    unavailable_people: dict[str, int] = Field(default_factory=dict)
    cost_increase_pct: float = Field(default=0, ge=-50, le=200)
    removed_certifications: list[str] = Field(default_factory=list)
    unavailable_partners: list[str] = Field(default_factory=list)
    extra_requirement: str = Field(default="", max_length=2000)


def load() -> dict:
    with session() as s:
        rows = s.scalars(select(CompanyRecord).order_by(CompanyRecord.kind, CompanyRecord.id)).all()
    company = {kind: [] for kind in KINDS if kind not in SINGLE}
    for row in rows:
        if row.kind in SINGLE:
            company[row.kind] = row.data
        else:
            company[row.kind].append(row.data)
    return company


def with_changes(company: dict, changes: Changes) -> dict:
    company = copy.deepcopy(company)
    company["all_certifications"] = list(company["certifications"])  # so a removed one is still recognised
    for role, people in changes.unavailable_people.items():
        for person in [e for e in company["employees"] if e["role"] == role and e["available"]][:people]:
            person["available"] = False
    company["finance"]["cost_increase_pct"] += changes.cost_increase_pct
    company["certifications"] = [c for c in company["certifications"] if c["name"] not in changes.removed_certifications]
    for partner in company["partners"]:
        if partner["id"] in changes.unavailable_partners:
            partner["available"] = False
    return company


Kind = Literal["profile", "finance", "employees", "certifications", "projects", "partners"]


def save(kind: str, record_id: str, data: dict) -> dict:
    clean = KINDS[kind](**data).model_dump(mode="json")
    with session() as s:
        s.merge(CompanyRecord(kind=kind, id=record_id, data=clean))
    return clean
