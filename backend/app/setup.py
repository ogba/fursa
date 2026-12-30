"""Prepare the mock data. Run it again any time: finished steps are skipped.

    python -m app.setup           prepare everything
    python -m app.setup --reset   delete all runs and start fresh
"""

import json
import sys

import psycopg
from psycopg import sql
from sqlalchemy import delete, select

from . import agent, predict, rag, runs, store
from .config import settings
from .db import Base, Event, File, Record, Run, engine, session


def create_database() -> None:
    server, name = settings().database_url.rsplit("/", 1)
    with psycopg.connect(f"{server}/postgres", autocommit=True) as db:
        if not db.execute("SELECT 1 FROM pg_database WHERE datname = %s", [name]).fetchone():
            db.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
    Base.metadata.create_all(engine())


def mock_company() -> dict:
    return json.loads((settings().data_dir / "company.json").read_text())


def reset() -> None:
    if runs.busy():
        raise RuntimeError("The agent is still working. Wait for it to finish.")
    with session() as s:
        old = list(s.scalars(select(Run.id)))
        for table in (Event, Run, File, Record):
            s.execute(delete(table))
        s.add(Record(id="company", data=mock_company()))
        store.load_tenders(s)
    for run_id in old:
        agent.graph().checkpointer.delete_thread(run_id)


def main() -> None:
    create_database()
    with session() as s:
        empty = not s.get(Record, "company")
    if empty or "--reset" in sys.argv:
        reset()
    else:
        with session() as s:
            company = s.get(Record, "company")  # a new money rule gets its first value, your changes stay
            company.data = company.data | {"finance": mock_company()["finance"] | company.data["finance"]}
            store.load_tenders(s)  # new versions of the files replace the old ones
    print("  The tenders and the mock company are ready", flush=True)
    if not rag.ready():
        print(f"  Indexed {rag.build_index()} rules for search", flush=True)
    _, score, bids = predict.model()
    print(f"  The prediction model learned from {bids} mock bids (score {score} of 1)", flush=True)
    print("  Everything is ready", flush=True)


if __name__ == "__main__":
    main()
