"""Start, continue and decide runs. Each run works in its own thread."""

import logging
import secrets
import threading
from datetime import datetime

from fastapi import HTTPException
from langgraph.types import Command
from sqlalchemy import func, select, update

from ..config import settings
from ..database import events, store
from ..database.tables import Run, now, session
from ..mcp.client import ServerDown
from ..tracing import recorder, story
from . import graph
from .brains import BrainError

log = logging.getLogger("fursa")
_working: set[str] = set()
_lock = threading.Lock()


def _place(run_id: str) -> dict:
    return {"configurable": {"thread_id": run_id}, "recursion_limit": 100}


def create(tender_id: str, mode: str) -> str:
    if mode == "live" and not settings().live_ready:
        raise HTTPException(
            409, "There is no OpenAI key. Add OPENAI_API_KEY to the .env file, or use the built-in rules."
        )
    try:
        store.tender(tender_id)
    except ValueError as error:
        raise HTTPException(404, "I can't find that tender.") from error
    run_id = secrets.token_hex(8)
    with session() as s:
        last = s.scalar(select(func.max(Run.number)).where(Run.tender_id == tender_id)) or 0
        s.add(Run(id=run_id, tender_id=tender_id, number=last + 1, mode=mode, usage={}, decisions=[]))
    return run_id


def _work(run_id: str, given, part: str, about: str) -> None:
    started, outcome = now(), {}
    with session() as s:
        run = s.get(Run, run_id)
    try:
        tender = store.tender(run.tender_id)
        shown = {"request": about, "tender": recorder.view(story.tender_card, tender), "mode": run.mode}
        with (
            recorder.run(run_id, tender, run.number, run.mode),
            recorder.step(recorder.titled(part, tender["title"]), "agent", shown, run_id=run_id) as seen,
        ):
            if isinstance(given, dict):  # a new run, not one that goes on
                name = f"{events.step_number(run_id)} · Input · request and tender"
                recorder.note(name, "span", recorder.view(story.the_input, given, tender))
            state = graph.agent().invoke(given, _place(run_id))
            seen.update(output=recorder.view(story.recommendation, state["result"]))
        outcome = {"status": "waiting", "result": state["result"], "error": ""}
    except (BrainError, ServerDown) as error:
        outcome = {"status": "stopped", "error": str(error)}
    except Exception:
        log.exception("run %s stopped", run_id)
        outcome = {
            "status": "stopped",
            "error": "Something broke on our side. The steps so far are saved. Press Continue to try again.",
        }
    finally:
        with session() as s:
            run = s.get(Run, run_id)
            for key, value in outcome.items():
                setattr(run, key, value)
            run.seconds = round(run.seconds + (now() - started).total_seconds(), 1)
        events.add(run_id, "node", node="you_decide") if outcome.get("status") == "waiting" else events.add(
            run_id, "stopped", message=outcome.get("error", "")
        )
        with _lock:
            _working.discard(run_id)
        recorder.flush()


def _start(run_id: str, given, wait: bool, part: str, about: str) -> None:
    """part and about are the name and the reason of this part in the record."""
    with _lock:
        if run_id in _working:
            raise HTTPException(409, "The agent is already working on this.")
        _working.add(run_id)
    if wait:
        _work(run_id, given, part, about)
    else:
        threading.Thread(target=_work, args=(run_id, given, part, about), daemon=True).start()


def begin(run_id: str, wait: bool = False) -> None:
    with session() as s:
        run = s.get(Run, run_id)
    state = graph.start_state(run_id, run.mode, run.tender_id)
    _start(run_id, state, wait, f"Evaluation · {run.tender_id}", state["items"][0]["content"])


def _move(run_id: str, before: str, to: str, problem: str) -> None:
    """Change the status only if it is what we expect, so two clicks can't both count."""
    with session() as s:
        changed = s.execute(update(Run).where(Run.id == run_id, Run.status == before).values(status=to)).rowcount
        if not changed:
            raise HTTPException(409 if s.get(Run, run_id) else 404, problem)


def resume(run_id: str, wait: bool = False) -> None:
    _move(run_id, "stopped", "running", "Only a stopped run can continue.")
    state = graph.agent().get_state(_place(run_id))
    if state.values:  # everything it learned stays, and it gets a fresh allowance of turns
        with session() as s:
            why = s.get(Run, run_id).error
        given = Command(update={"turns": 0, "returns": 0}, goto=state.next)
        _start(run_id, given, wait, "Continued after a stop", f"It stopped because: {why}")
    else:
        begin(run_id, wait)


def decide(run_id: str, action: str, note: str, wait: bool = False) -> None:
    to = {"approve": "approved", "reject": "rejected", "look_again": "running"}[action]
    _move(run_id, "waiting", to, "This run is not waiting for a decision.")
    with session() as s:
        run = s.get(Run, run_id)
        run.decisions = [*run.decisions, {"action": action, "note": note, "at": now().isoformat()}]
    events.add(run_id, "decision", action=action, note=note)
    _record_decision(run, action, note)
    answer = Command(resume={"action": action, "note": note})
    if action == "look_again":
        _start(run_id, answer, wait, "Further investigation", note)
    else:
        graph.agent().invoke(answer, _place(run_id))


def _record_decision(run: Run, action: str, note: str) -> None:
    ready = [e["at"] for e in events.after(run.id) if e["kind"] == "accepted"][-1]
    waited = round((now() - datetime.fromisoformat(ready)).total_seconds())
    with recorder.run(run.id, store.tender(run.tender_id), run.number, run.mode):
        name = f"{events.step_number(run.id)} · Human decision · {story.DECISIONS[action]}"
        shown = {"the_person_saw": recorder.view(story.recommendation, run.result)}
        with recorder.step(name, "span", shown, run_id=run.id) as seen:
            seen.update(output={"decision": action, "note": note}, metadata={"seconds_until_the_decision": waited})
        recorder.score(run.id, "your_decision", action, note)
    recorder.flush()


def mark_stopped() -> None:
    """At startup, anything still 'running' was cut off by a restart."""
    with session() as s:
        s.execute(
            update(Run)
            .where(Run.status == "running")
            .values(status="stopped", error="The server restarted during the analysis.")
        )


def busy() -> bool:
    return bool(_working)
