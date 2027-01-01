"""Prepare the data. main.py runs this every time the app starts.

It keeps the evaluations, the uploads and the company that are already in the database.

python -m app.setup           prepare everything
python -m app.setup --reset   delete all evaluations and uploads, and start fresh
"""

import json
import sys

import psycopg
from psycopg import sql
from sqlalchemy import delete, select

from .agent import chat, evaluation_manager
from .agent.graph import get_agent
from .config import settings
from .database import tender_store
from .database.tables import (
    COMPANY_ID,
    Base,
    ChatQuestion,
    Evaluation,
    EvaluationEvent,
    Record,
    StoredFile,
    database_engine,
    open_session,
)
from .prediction import win_model
from .rag import rulebook


def main() -> None:
    """Prepare the database, the search index and the prediction model."""
    # Step 1: The database, with the tenders and our company
    create_database()
    with open_session() as session:
        database_is_empty = session.get(Record, COMPANY_ID) is None
    if database_is_empty or "--reset" in sys.argv:
        reset()
    else:
        with open_session() as session:
            tender_store.update_practice_tenders(session)
    get_agent()  # also brings evaluations from an older version up to date
    print("  The tenders and the mock company are ready", flush=True)

    # Step 2: The search index for the rulebook
    number_of_rules = rulebook.build_index()
    print(f"  Indexed {number_of_rules} rules for search", flush=True)

    # Step 3: The prediction model
    trained_model = win_model.get_trained_model()
    print(f"  The prediction model learned from {trained_model.number_of_bids} mock bids", flush=True)
    print("  Everything is ready", flush=True)


def create_database() -> None:
    """Create the database and our tables, if they are not there yet."""
    server_address, database_name = settings().database_url.rsplit("/", 1)
    # We can't connect to a database that does not exist. So we connect to "postgres", which always exists
    with psycopg.connect(f"{server_address}/postgres", autocommit=True) as connection:
        database_exists = connection.execute("SELECT 1 FROM pg_database WHERE datname = %s", [database_name]).fetchone()
        if not database_exists:
            connection.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(database_name)))
    Base.metadata.create_all(database_engine())


def reset() -> None:
    """Delete everything, and load the tenders and the company again from the data folder.

    The "reset" button (api/company.py), the first start and the tests use this.
    """
    # Step 1: Stop if the agent works now. It would write into data that is gone
    if evaluation_manager.is_any_evaluation_working() or chat.is_any_question_working():
        raise RuntimeError("The agent is still working. Wait for it to finish.")

    # Step 2: Delete our rows and load the first data again
    company = json.loads((settings().data_dir / "company.json").read_text())
    with open_session() as session:
        old_evaluation_ids = list(session.scalars(select(Evaluation.id)))
        for table in (ChatQuestion, EvaluationEvent, Evaluation, StoredFile, Record):
            session.execute(delete(table))
        session.add(Record(id=COMPANY_ID, data=company))
        tender_store.load_included_tenders(session)

    # Step 3: Delete what LangGraph saved. It has its own tables for the state of each evaluation
    for evaluation_id in old_evaluation_ids:
        get_agent().checkpointer.delete_thread(evaluation_id)


if __name__ == "__main__":
    main()
