"""Save and read the visible steps of a run. The live screen shows them in order.

Kinds of events:

    node          the agent moved to another step of the graph
    tool_call     the agent asked for a tool
    tool_result   the tool answered
    returned      the guardrails refused the answer
    accepted      the guardrails accepted the answer
    decision      the person decided
    stopped       something went wrong
"""

from sqlalchemy import func, select

from .tables import Event, open_session


def add_event(run_id: str, kind: str, **details) -> None:
    """Example: add_event(run_id, "node", node="think")"""
    with open_session() as session:
        session.add(Event(run_id=run_id, data={"kind": kind, **details}))


def list_events(run_id: str, after_id: int = 0) -> list[dict]:
    """The events of a run, in order. after_id skips the ones that the screen already has."""
    query = select(Event).where(Event.run_id == run_id, Event.id > after_id).order_by(Event.id)
    with open_session() as session:
        events = session.scalars(query)
        return [{"id": event.id, "at": event.at.isoformat(), **event.data} for event in events]


def next_step_number(run_id: str) -> str:
    """The number of the current step in the Langfuse record, such as "07".

    The input is step 1. After that, every choice, tool call, check, recommendation and decision
    counts. We count the saved events, so the numbers go on after a stop.
    So save the event of a step before you ask for its number.
    """
    kind = Event.data["kind"].astext
    node = Event.data["node"].astext
    is_a_step = kind.in_(["tool_call", "accepted", "decision"]) | node.in_(["think", "check"])
    with open_session() as session:
        steps_so_far = session.scalar(select(func.count()).where(Event.run_id == run_id, is_a_step))
    return f"{steps_so_far + 1:02}"
