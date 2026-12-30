"""Prepare the data. The app runs this every time it starts. Finished steps are skipped.

python -m app.setup           prepare everything
python -m app.setup --reset   delete all runs and uploads, and start fresh
"""

import json
import sys

import psycopg
from psycopg import sql
from sqlalchemy import delete, select

from .agent import run_manager
from .agent.graph import get_agent
from .config import settings
from .database import tender_store
from .database.tables import COMPANY_ID, Base, Event, File, Record, Run, database_engine, open_session
from .prediction import win_model
from .rag import rulebook


def main() -> None:
    # Step 1: The database, with the tenders and our company
    create_database()
    with open_session() as session:
        is_empty = session.get(Record, COMPANY_ID) is None
    if is_empty or "--reset" in sys.argv:
        reset()
    print("  The tenders and the mock company are ready", flush=True)

    # Step 2: The search index for the rulebook
    number_of_rules = rulebook.build_index()
    print(f"  Indexed {number_of_rules} rules for search", flush=True)

    # Step 3: The prediction model
    model = win_model.trained_model()
    print(
        f"  The prediction model learned from {model.number_of_bids} mock bids (score {model.score} of 1)", flush=True
    )
    print("  Everything is ready", flush=True)


def create_database() -> None:
    """Create the database and our tables, if they are not there yet."""
    server, name = settings().database_url.rsplit("/", 1)
    # We can't connect to a database that does not exist. So we connect to "postgres", which always exists
    with psycopg.connect(f"{server}/postgres", autocommit=True) as connection:
        found = connection.execute("SELECT 1 FROM pg_database WHERE datname = %s", [name]).fetchone()
        if not found:
            connection.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
    Base.metadata.create_all(database_engine())


def reset() -> None:
    """Delete everything, and load the tenders and the company again from the data folder."""
    if run_manager.any_run_is_working():
        raise RuntimeError("The agent is still working. Wait for it to finish.")

    company = json.loads((settings().data_dir / "company.json").read_text())
    with open_session() as session:
        old_run_ids = list(session.scalars(select(Run.id)))
        for table in (Event, Run, File, Record):
            session.execute(delete(table))
        session.add(Record(id=COMPANY_ID, data=company))
        tender_store.load_included_tenders(session)

    # LangGraph has its own saved state for each run
    for run_id in old_run_ids:
        get_agent().checkpointer.delete_thread(run_id)


if __name__ == "__main__":
    main()
