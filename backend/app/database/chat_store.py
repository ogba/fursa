"""Save and read the chat about an evaluation. One row is one question with its answer.

agent/chat.py writes the rows while the agent works. api/chat.py reads them for the screen.

The status of a question:   working -> answered or failed
"""

import copy

from sqlalchemy import delete, select, update

from .tables import ChatQuestion, current_time, open_session


def add_question(evaluation_id: str, question: str) -> int:
    """Save a new question and return its id. If the last one failed and is asked again, the new one replaces it."""
    with open_session() as session:
        newest_first = (
            select(ChatQuestion).where(ChatQuestion.evaluation_id == evaluation_id).order_by(ChatQuestion.id.desc())
        )
        last_question = session.scalars(newest_first.limit(1)).first()
        if last_question and last_question.status == "failed" and last_question.question == question:
            session.execute(delete(ChatQuestion).where(ChatQuestion.id == last_question.id))
        new_question = ChatQuestion(evaluation_id=evaluation_id, question=question)
        session.add(new_question)
        session.flush()  # the database gives the row its id now
        return new_question.id


def list_questions(evaluation_id: str) -> list[ChatQuestion]:
    """The whole chat about one evaluation, the oldest question first."""
    query = select(ChatQuestion).where(ChatQuestion.evaluation_id == evaluation_id).order_by(ChatQuestion.id)
    with open_session() as session:
        return list(session.scalars(query))


def save_step(question_id: int, step_kind: str, **details) -> None:
    """Save one visible step. It has the same shape as an event in event_store.py, so the screen shows both alike."""
    with open_session() as session:
        question = session.get(ChatQuestion, question_id)
        step = {"id": len(question.steps) + 1, "at": current_time().isoformat(), "kind": step_kind, **details}
        # A new list, because SQLAlchemy does not see a change inside the old one
        question.steps = question.steps + [step]


def add_token_usage(question_id: int, token_usage: dict) -> None:
    """Add the tokens of one AI request to the total of this question."""
    with open_session() as session:
        question = session.get(ChatQuestion, question_id)
        total_usage = copy.copy(question.token_usage)
        for token_kind, token_count in token_usage.items():
            total_usage[token_kind] = total_usage.get(token_kind, 0) + token_count
        question.token_usage = total_usage


def save_answer(question_id: int, answer: str, conversation_items: list[dict]) -> None:
    """The agent has answered. conversation_items is what the AI model must remember for the next question."""
    with open_session() as session:
        question = session.get(ChatQuestion, question_id)
        question.status = "answered"
        question.answer = answer
        question.conversation_items = conversation_items
        question.working_seconds = _seconds_since(question.created_at)


def save_failure(question_id: int, error_message: str) -> None:
    """Something went wrong. The person sees the message and can ask again."""
    with open_session() as session:
        question = session.get(ChatQuestion, question_id)
        question.status = "failed"
        question.error_message = error_message
        question.working_seconds = _seconds_since(question.created_at)


def mark_interrupted_questions_as_failed() -> None:
    """At startup, a question that is still "working" was cut off by a restart."""
    update_command = (
        update(ChatQuestion)
        .where(ChatQuestion.status == "working")
        .values(status="failed", error_message="The server restarted before the agent could answer.")
    )
    with open_session() as session:
        session.execute(update_command)


def _seconds_since(start_time) -> float:
    return round((current_time() - start_time).total_seconds(), 1)
