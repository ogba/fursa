"""The database tables, and how to open a connection to PostgreSQL.

There are four tables:

    records   the tenders and our company, one row each
    files     the original PDF of each tender, and its logo
    runs      one row for each analysis
    events    the visible steps of each analysis, in order

LangGraph adds its own tables to the same database, to remember where each run is.
Other files don't write SQL connections themselves. They use open_session().
"""

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from functools import cache

from sqlalchemy import DateTime, Engine, Float, ForeignKey, Integer, LargeBinary, String, Text, create_engine
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column

from ..config import settings

COMPANY_ID = "company"  # our company is one row in the records table, next to the tenders


def current_time() -> datetime:
    return datetime.now(UTC)


class Base(DeclarativeBase):
    """SQLAlchemy collects every table that inherits from this class."""


class Record(Base):
    """One tender, or our company. The details are JSON, so a tender can have any fields."""

    __tablename__ = "records"
    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    data: Mapped[dict] = mapped_column(JSONB)


class File(Base):
    """The file of a tender, exactly as it came. The logo of T-201 has the id "T-201-logo"."""

    __tablename__ = "files"
    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    name: Mapped[str] = mapped_column(Text)
    content: Mapped[bytes] = mapped_column(LargeBinary)


class Run(Base):
    """One analysis of one tender."""

    __tablename__ = "runs"
    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    tender_id: Mapped[str] = mapped_column(String(40), index=True)
    number: Mapped[int] = mapped_column(Integer, default=1)  # 1 for the first analysis of this tender, then 2...
    status: Mapped[str] = mapped_column(String(20), default="running")  # running, stopped, waiting, approved, rejected
    mode: Mapped[str] = mapped_column(String(10))  # live (AI model) or offline (built-in rules)
    result: Mapped[dict | None] = mapped_column(JSONB)
    usage: Mapped[dict] = mapped_column(JSONB, default=dict)  # how many tokens the AI model used
    error: Mapped[str] = mapped_column(Text, default="")
    decisions: Mapped[list] = mapped_column(JSONB, default=list)  # what the person decided
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=current_time)
    seconds: Mapped[float] = mapped_column(Float, default=0)


class Event(Base):
    """One visible step of a run. The live screen reads these in order."""

    __tablename__ = "events"
    id: Mapped[int] = mapped_column(primary_key=True)
    run_id: Mapped[str] = mapped_column(ForeignKey("runs.id", ondelete="CASCADE"), index=True)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=current_time)
    data: Mapped[dict] = mapped_column(JSONB)


@cache  # one engine for the whole app: it keeps a pool of open connections
def database_engine() -> Engine:
    # SQLAlchemy needs the name of the driver (psycopg) inside the address
    address = settings().database_url.replace("postgresql://", "postgresql+psycopg://", 1)
    return create_engine(address, pool_pre_ping=True)


@contextmanager
def open_session() -> Iterator[Session]:
    """Open a database session. It saves at the end, or undoes everything if there was an error.

    Example:
        with open_session() as session:
            run = session.get(Run, run_id)
    """
    with Session(database_engine(), expire_on_commit=False) as session, session.begin():
        yield session
