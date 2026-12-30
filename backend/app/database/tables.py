"""The database tables, and how to open a connection to PostgreSQL.

There are five tables:

    records   the tenders and our company, one row each
    files     the original PDF of each tender, and its logo
    runs      one row for each evaluation
    events    the visible steps of each analysis, in order
    chat      the questions about a finished evaluation, with their answers

Each class below is one table, and each line in it is one column. An object of the class is one row.

LangGraph adds its own tables to the same database, to remember where each evaluation is.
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
    """Now, in UTC. The screen turns it into the local time."""
    return datetime.now(UTC)


class Base(DeclarativeBase):
    """SQLAlchemy collects every table that inherits from this class."""


class Record(Base):
    """One tender, or our company. The details are JSON, so a tender can have any fields."""

    __tablename__ = "records"
    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    data: Mapped[dict] = mapped_column(JSONB)


class StoredFile(Base):
    """The file of a tender, exactly as it came. The logo of T-201 has the id "T-201-logo"."""

    __tablename__ = "files"
    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    name: Mapped[str] = mapped_column(Text)
    content: Mapped[bytes] = mapped_column(LargeBinary)


class Evaluation(Base):
    """One evaluation of one tender.

    The text in mapped_column() is the name in the database. Those names are older and shorter.
    We keep them, so saved data stays readable.
    """

    __tablename__ = "runs"
    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    tender_id: Mapped[str] = mapped_column(String(40), index=True)
    analysis_number: Mapped[int] = mapped_column("number", Integer, default=1)  # 1, 2, 3... for each tender
    status: Mapped[str] = mapped_column(String(20), default="running")  # running, stopped, waiting, approved, rejected
    execution_mode: Mapped[str] = mapped_column("mode", String(10))  # live (AI model) or offline (built-in rules)
    final_recommendation: Mapped[dict | None] = mapped_column("result", JSONB)
    token_usage: Mapped[dict] = mapped_column("usage", JSONB, default=dict)  # how many tokens the AI model used
    error_message: Mapped[str] = mapped_column("error", Text, default="")
    manager_decisions: Mapped[list] = mapped_column("decisions", JSONB, default=list)  # what the manager decided
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=current_time)
    working_seconds: Mapped[float] = mapped_column("seconds", Float, default=0)


class EvaluationEvent(Base):
    """One visible step of an evaluation. The live screen reads these in order."""

    __tablename__ = "events"
    id: Mapped[int] = mapped_column(primary_key=True)
    evaluation_id: Mapped[str] = mapped_column("run_id", ForeignKey("runs.id", ondelete="CASCADE"), index=True)
    happened_at: Mapped[datetime] = mapped_column("at", DateTime(timezone=True), default=current_time)
    data: Mapped[dict] = mapped_column(JSONB)


class ChatQuestion(Base):
    """One question in the chat about an evaluation, with the steps and the answer of the agent."""

    __tablename__ = "chat"
    id: Mapped[int] = mapped_column(primary_key=True)
    evaluation_id: Mapped[str] = mapped_column("run_id", ForeignKey("runs.id", ondelete="CASCADE"), index=True)
    question: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20), default="working")  # working, answered, failed
    answer: Mapped[str] = mapped_column(Text, default="")
    error_message: Mapped[str] = mapped_column("error", Text, default="")
    steps: Mapped[list] = mapped_column(JSONB, default=list)  # what the screen shows, like the events of an evaluation
    conversation_items: Mapped[list] = mapped_column(JSONB, default=list)  # what the AI model remembers
    token_usage: Mapped[dict] = mapped_column("usage", JSONB, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=current_time)
    working_seconds: Mapped[float] = mapped_column("seconds", Float, default=0)


@cache  # one engine for the whole app: it keeps a pool of open connections
def database_engine() -> Engine:
    """The connection to PostgreSQL. open_session() below uses it."""
    # SQLAlchemy needs the name of the driver (psycopg) inside the address
    database_address = settings().database_url.replace("postgresql://", "postgresql+psycopg://", 1)
    return create_engine(database_address, pool_pre_ping=True)


@contextmanager
def open_session() -> Iterator[Session]:
    """Open a database session. It saves at the end, or undoes everything if there was an error.

    expire_on_commit=False: we can still read an object after its session is closed.

    Example:
        with open_session() as session:
            evaluation = session.get(Evaluation, evaluation_id)
    """
    with Session(database_engine(), expire_on_commit=False) as session, session.begin():
        yield session
