"""Read and change the rows of the runs table. One run is one analysis of one tender."""

import secrets

from sqlalchemy import func, select, update

from .tables import Run, current_time, open_session


def get_run(run_id: str) -> Run | None:
    with open_session() as session:
        return session.get(Run, run_id)


def list_runs() -> list[Run]:
    """Every run, the newest first."""
    with open_session() as session:
        return list(session.scalars(select(Run).order_by(Run.created_at.desc())))


def add_run(tender_id: str, mode: str) -> str:
    """Save a new run and return its id. Its number is 1 for the first analysis of a tender, then 2, 3..."""
    run_id = secrets.token_hex(8)
    with open_session() as session:
        last_number = session.scalar(select(func.max(Run.number)).where(Run.tender_id == tender_id)) or 0
        session.add(Run(id=run_id, tender_id=tender_id, number=last_number + 1, mode=mode, usage={}, decisions=[]))
    return run_id


def change_status(run_id: str, expected: str, new: str) -> bool:
    """Change the status only if it is what we expect. Returns False if it was not.

    The check and the change are one database command. So if a person clicks twice, only the first click counts.
    """
    command = update(Run).where(Run.id == run_id, Run.status == expected).values(status=new)
    with open_session() as session:
        return session.execute(command).rowcount > 0


def save_waiting(run_id: str, result: dict, seconds: float) -> None:
    """The agent finished. Now the run waits for a person."""
    with open_session() as session:
        run = session.get(Run, run_id)
        run.status = "waiting"
        run.result = result
        run.error = ""
        run.seconds = round(run.seconds + seconds, 1)


def save_stopped(run_id: str, error: str, seconds: float) -> None:
    """Something went wrong. The person sees the error and can press Continue."""
    with open_session() as session:
        run = session.get(Run, run_id)
        run.status = "stopped"
        run.error = error
        run.seconds = round(run.seconds + seconds, 1)


def add_decision(run_id: str, action: str, note: str) -> Run:
    """Save what the person decided."""
    decision = {"action": action, "note": note, "at": current_time().isoformat()}
    with open_session() as session:
        run = session.get(Run, run_id)
        run.decisions = [*run.decisions, decision]
        return run


def add_usage(run_id: str, usage: dict) -> None:
    """Add the tokens of one AI request to the total of the run."""
    with open_session() as session:
        run = session.get(Run, run_id, with_for_update=True)
        total = dict(run.usage)
        for name, amount in usage.items():
            total[name] = round(total.get(name, 0) + amount, 2)
        run.usage = total


def mark_interrupted_runs_as_stopped() -> None:
    """At startup, anything that is still "running" was cut off by a restart."""
    command = (
        update(Run)
        .where(Run.status == "running")
        .values(status="stopped", error="The server restarted during the analysis.")
    )
    with open_session() as session:
        session.execute(command)
