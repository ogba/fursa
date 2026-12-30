"""Read and change the rows of the runs table. One row is one evaluation of one tender.

evaluation_manager.py changes the rows while the agent works. api/runs.py reads them for the screens.
"""

import secrets

from sqlalchemy import func, select, update

from .tables import Evaluation, current_time, open_session


def get_evaluation(evaluation_id: str) -> Evaluation | None:
    """One evaluation, or None if there is no such id."""
    with open_session() as session:
        return session.get(Evaluation, evaluation_id)


def list_evaluations() -> list[Evaluation]:
    """Every evaluation, the newest first."""
    with open_session() as session:
        return list(session.scalars(select(Evaluation).order_by(Evaluation.created_at.desc())))


def create_evaluation(tender_id: str, execution_mode: str) -> str:
    """Save a new evaluation and return its id. The first analysis of a tender has the number 1, then 2, 3..."""
    evaluation_id = secrets.token_hex(8)
    with open_session() as session:
        highest_number = select(func.max(Evaluation.analysis_number)).where(Evaluation.tender_id == tender_id)
        last_analysis_number = session.scalar(highest_number) or 0  # None means: this is the first one
        session.add(
            Evaluation(
                id=evaluation_id,
                tender_id=tender_id,
                analysis_number=last_analysis_number + 1,
                execution_mode=execution_mode,
                token_usage={},
                manager_decisions=[],
            )
        )
    return evaluation_id


def change_status(evaluation_id: str, expected_status: str, new_status: str) -> bool:
    """Change the status only if it is what we expect. Returns False if it was not.

    The check and the change are one database command. So if a person clicks twice, only the first click counts.
    """
    update_command = (
        update(Evaluation)
        .where(Evaluation.id == evaluation_id, Evaluation.status == expected_status)
        .values(status=new_status)
    )
    with open_session() as session:
        return session.execute(update_command).rowcount > 0


def save_as_waiting(evaluation_id: str, final_recommendation: dict, working_seconds: float) -> None:
    """The agent finished. Now the evaluation waits for the manager."""
    with open_session() as session:
        evaluation = session.get(Evaluation, evaluation_id)
        evaluation.status = "waiting"
        evaluation.final_recommendation = final_recommendation
        evaluation.error_message = ""
        evaluation.working_seconds = round(evaluation.working_seconds + working_seconds, 1)


def save_as_stopped(evaluation_id: str, error_message: str, working_seconds: float) -> None:
    """Something went wrong. The person sees the error and can press Continue."""
    with open_session() as session:
        evaluation = session.get(Evaluation, evaluation_id)
        evaluation.status = "stopped"
        evaluation.error_message = error_message
        evaluation.working_seconds = round(evaluation.working_seconds + working_seconds, 1)


def add_manager_decision(evaluation_id: str, action: str, note: str) -> Evaluation:
    """Save what the manager decided. After "look again" there can be several decisions, so it is a list."""
    manager_decision = {"action": action, "note": note, "at": current_time().isoformat()}
    with open_session() as session:
        evaluation = session.get(Evaluation, evaluation_id)
        # A new list, because SQLAlchemy does not see a change inside the old one
        evaluation.manager_decisions = evaluation.manager_decisions + [manager_decision]
        return evaluation


def add_token_usage(evaluation_id: str, token_usage: dict) -> None:
    """Add the tokens of one AI request to the total of the evaluation."""
    with open_session() as session:
        evaluation = session.get(Evaluation, evaluation_id, with_for_update=True)
        total_usage = dict(evaluation.token_usage)  # a copy, for the same reason as above
        for token_kind, token_count in token_usage.items():
            total_usage[token_kind] = round(total_usage.get(token_kind, 0) + token_count, 2)
        evaluation.token_usage = total_usage


def mark_interrupted_evaluations_as_stopped() -> None:
    """At startup, anything that is still "running" was cut off by a restart."""
    update_command = (
        update(Evaluation)
        .where(Evaluation.status == "running")
        .values(status="stopped", error_message="The server restarted during the analysis.")
    )
    with open_session() as session:
        session.execute(update_command)
