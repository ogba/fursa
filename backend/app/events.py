"""The activity log of a run: what the agent did, in order, as a person can read it.

It never holds the model's private reasoning, only tools, results and decisions.
"""

from sqlalchemy import select

from .db import Assessment, Event, session


def add(run_id: str, kind: str, **data) -> None:
    with session() as s:
        s.add(Event(assessment_id=run_id, data={"kind": kind, **data}))
        if kind == "usage":
            run = s.get(Assessment, run_id, with_for_update=True)
            run.usage = {k: round(run.usage.get(k, 0) + v, 2) for k, v in data.items()}


def after(run_id: str, last: int = 0) -> list[dict]:
    with session() as s:
        rows = s.scalars(select(Event).where(Event.assessment_id == run_id, Event.id > last).order_by(Event.id))
        return [{"id": e.id, "at": e.at.isoformat(), **e.data} for e in rows]
