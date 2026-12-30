"""Database tables. PostgreSQL holds everything except the search index."""

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, date, datetime
from functools import cache

from sqlalchemy import JSON, Date, DateTime, Float, ForeignKey, Integer, String, Text, create_engine
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column

from .config import settings

Json = JSON().with_variant(JSONB(), "postgresql")


def now() -> datetime:
    return datetime.now(UTC)


class Base(DeclarativeBase):
    pass


class Tender(Base):
    """A real public listing from Etimad. Fields starting with ml_ come from our model."""

    __tablename__ = "tenders"
    ref: Mapped[str] = mapped_column(String(40), primary_key=True)
    title: Mapped[str] = mapped_column(Text)
    agency: Mapped[str] = mapped_column(Text)
    branch: Mapped[str] = mapped_column(Text, default="")
    activity: Mapped[str] = mapped_column(Text)
    type: Mapped[str] = mapped_column(String(80))
    sector: Mapped[str] = mapped_column(String(60), index=True)
    kind: Mapped[str] = mapped_column(String(20))
    published: Mapped[date] = mapped_column(Date, index=True)
    ml_sectors: Mapped[dict] = mapped_column(Json, default=dict)  # the three most likely sectors
    ml_fit: Mapped[float] = mapped_column(Float, default=0, index=True)


class TenderDocument(Base):
    """Requirements for a tender. source is 'simulated' or 'uploaded', never 'official'."""

    __tablename__ = "tender_documents"
    id: Mapped[int] = mapped_column(primary_key=True)
    tender_ref: Mapped[str] = mapped_column(ForeignKey("tenders.ref"), index=True)
    source: Mapped[str] = mapped_column(String(20))
    title: Mapped[str] = mapped_column(String(300))
    text: Mapped[str] = mapped_column(Text)
    added_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class CompanyRecord(Base):
    """One employee, certificate, project, partner, or the company profile itself."""

    __tablename__ = "company_records"
    kind: Mapped[str] = mapped_column(String(20), primary_key=True)
    id: Mapped[str] = mapped_column(String(60), primary_key=True)
    data: Mapped[dict] = mapped_column(Json)


class Assessment(Base):
    __tablename__ = "assessments"
    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    tender_ref: Mapped[str] = mapped_column(ForeignKey("tenders.ref"), index=True)
    scenario: Mapped[str | None] = mapped_column(String(40), index=True)
    version: Mapped[int] = mapped_column(Integer, default=1)
    # running, interrupted, failed, draft, pending, approved, rejected
    status: Mapped[str] = mapped_column(String(20), default="running", index=True)
    mode: Mapped[str] = mapped_column(String(10))  # live or offline
    changes: Mapped[dict] = mapped_column(Json, default=dict)
    case: Mapped[dict] = mapped_column(Json, default=dict)  # everything the agent was given, frozen
    result: Mapped[dict | None] = mapped_column(Json)
    usage: Mapped[dict] = mapped_column(Json, default=dict)
    error: Mapped[str] = mapped_column(Text, default="")
    decisions: Mapped[list] = mapped_column(Json, default=list)
    sample: Mapped[bool] = mapped_column(default=False)  # made during setup, not by a person
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    seconds: Mapped[float] = mapped_column(Float, default=0)


class Event(Base):
    """One visible step of a run, in order. The live view and the replay both read these."""

    __tablename__ = "events"
    id: Mapped[int] = mapped_column(primary_key=True)
    assessment_id: Mapped[str] = mapped_column(ForeignKey("assessments.id", ondelete="CASCADE"), index=True)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    data: Mapped[dict] = mapped_column(Json)


class Recording(Base):
    """A finished run kept for replay. Resetting the demo never deletes these."""

    __tablename__ = "recordings"
    scenario: Mapped[str] = mapped_column(String(40), primary_key=True)
    mode: Mapped[str] = mapped_column(String(10))
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    data: Mapped[dict] = mapped_column(Json)


class Activity(Base):
    __tablename__ = "activity"
    id: Mapped[int] = mapped_column(primary_key=True)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, index=True)
    who: Mapped[str] = mapped_column(String(200))
    what: Mapped[str] = mapped_column(Text)
    simulated: Mapped[bool] = mapped_column(default=False)


@cache
def engine():
    url = settings().database_url.replace("postgresql://", "postgresql+psycopg://", 1)
    return create_engine(url, pool_pre_ping=True)


@contextmanager
def session() -> Iterator[Session]:
    with Session(engine(), expire_on_commit=False) as s, s.begin():
        yield s
