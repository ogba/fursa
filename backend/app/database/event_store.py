"""Save and read the visible steps of an evaluation. The live screen shows them in order.

Kinds of events:

    node          the agent moved to another step of the graph
    tool_call     the agent asked for a tool
    tool_result   the tool answered
    returned      the guardrails refused the answer
    accepted      the guardrails accepted the answer
    decision      the person decided
    stopped       something went wrong

graph.py and evaluation_manager.py save the events. stream_events() in api/runs.py sends them to the screen.
"""

from sqlalchemy import func, select

from .tables import EvaluationEvent, open_session


def save_event(evaluation_id: str, event_kind: str, **details) -> None:
    """Save one event. **details takes any named values and puts them in a dictionary.

    Example: save_event(evaluation_id, "node", node="think")
    """
    with open_session() as session:
        session.add(EvaluationEvent(evaluation_id=evaluation_id, data={"kind": event_kind, **details}))


def list_events(evaluation_id: str, after_event_id: int = 0) -> list[dict]:
    """The events of an evaluation, in order. after_event_id skips the ones that the screen already has."""
    query = (
        select(EvaluationEvent)
        .where(EvaluationEvent.evaluation_id == evaluation_id, EvaluationEvent.id > after_event_id)
        .order_by(EvaluationEvent.id)
    )
    with open_session() as session:
        events = []
        for event in session.scalars(query):
            events.append({"id": event.id, "at": event.happened_at.isoformat(), **event.data})
        return events


def next_step_number(evaluation_id: str) -> str:
    """The number of the current step in the Langfuse record, such as "07".

    The input is step 1. After that, every choice, tool call, check, recommendation and decision
    counts. We count the saved events, so the numbers go on after a stop.
    So save the event of a step before you ask for its number.
    """
    # This builds a question for the database: | means "or". astext reads a value out of the JSON column
    event_kind = EvaluationEvent.data["kind"].astext
    step_name = EvaluationEvent.data["node"].astext
    is_a_numbered_step = event_kind.in_(["tool_call", "accepted", "decision"]) | step_name.in_(["think", "check"])
    with open_session() as session:
        finished_step_count = session.scalar(
            select(func.count()).where(EvaluationEvent.evaluation_id == evaluation_id, is_a_numbered_step)
        )
    return f"{finished_step_count + 1:02}"  # :02 writes two digits, 7 -> "07"
