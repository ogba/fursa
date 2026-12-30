"""The visible steps of a run: what the agent did, in order."""

from sqlalchemy import func, select

from .tables import Event, Run, session


def add(run_id: str, kind: str, **data) -> None:
    with session() as s:
        s.add(Event(run_id=run_id, data={"kind": kind, **data}))


def add_usage(run_id: str, usage: dict) -> None:
    with session() as s:
        run = s.get(Run, run_id, with_for_update=True)
        run.usage = {k: round(run.usage.get(k, 0) + v, 2) for k, v in usage.items()}


def step_number(run_id: str) -> str:
    """The number of the current step, for the record. It counts what is saved, so it goes on after a stop.

    The input is step 1. Then every choice, tool call, check, recommendation and decision counts.
    """
    kind, node = Event.data["kind"].astext, Event.data["node"].astext
    step = kind.in_(["tool_call", "accepted", "decision"]) | node.in_(["think", "check"])
    with session() as s:
        return f"{s.scalar(select(func.count()).where(Event.run_id == run_id, step)) + 1:02}"


def after(run_id: str, last: int = 0) -> list[dict]:
    with session() as s:
        rows = s.scalars(select(Event).where(Event.run_id == run_id, Event.id > last).order_by(Event.id))
        return [{"id": e.id, "at": e.at.isoformat(), **e.data} for e in rows]
