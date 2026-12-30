"""The visible steps of a run: what the agent did, in order."""

from sqlalchemy import select

from .tables import Event, Run, session


def add(run_id: str, kind: str, **data) -> None:
    with session() as s:
        s.add(Event(run_id=run_id, data={"kind": kind, **data}))


def add_usage(run_id: str, usage: dict) -> None:
    with session() as s:
        run = s.get(Run, run_id, with_for_update=True)
        run.usage = {k: round(run.usage.get(k, 0) + v, 2) for k, v in usage.items()}


def after(run_id: str, last: int = 0) -> list[dict]:
    with session() as s:
        rows = s.scalars(select(Event).where(Event.run_id == run_id, Event.id > last).order_by(Event.id))
        return [{"id": e.id, "at": e.at.isoformat(), **e.data} for e in rows]
