"""Start, continue and decide assessments. Each run works in its own thread."""

import logging
import secrets
import threading

from fastapi import HTTPException
from langgraph.types import Command
from sqlalchemy import func, select, update

from . import agent, cases, events
from .brains import BrainError
from .company import Changes
from .config import settings
from .db import Activity, Assessment, Recording, Tender, now, session

log = logging.getLogger("fursa")
_working: set[str] = set()
_lock = threading.Lock()


def note(who: str, what: str, simulated: bool = False, at=None) -> None:
    with session() as s:
        s.add(Activity(who=who, what=what, simulated=simulated, at=at or now()))


def create(ref: str, changes: Changes, mode: str, scenario: str | None = None, sample: bool = False) -> str:
    if mode == "live" and not settings().live_ready:
        raise HTTPException(409, "There is no OpenAI key yet. Add OPENAI_API_KEY to the .env file and restart, or use the offline rules.")
    case, run_id = cases.build(ref, changes), secrets.token_hex(8)
    with session() as s:
        s.get(Tender, ref, with_for_update=True)  # two quick clicks can't get the same version number
        last = s.scalar(select(func.max(Assessment.version)).where(Assessment.tender_ref == ref)) or 0
        s.add(Assessment(id=run_id, tender_ref=ref, scenario=scenario, version=last + 1, mode=mode, usage={}, decisions=[],
                         changes=changes.model_dump(), case=case, sample=sample))
    return run_id


def _work(run_id: str, given) -> None:
    config = {"configurable": {"thread_id": run_id}, "recursion_limit": 100}
    started = now()
    outcome: dict = {}
    try:
        state = agent.graph().invoke(given, config)
        outcome = {"status": "draft", "result": state["result"], "error": ""}
    except BrainError as error:
        outcome = {"status": "failed", "error": str(error)}
    except Exception:
        log.exception("run %s failed", run_id)
        outcome = {"status": "failed", "error": "Something broke on our side. The steps so far are saved. Press Continue to try again."}
    finally:
        with session() as s:
            run = s.get(Assessment, run_id)
            for key, value in outcome.items():
                setattr(run, key, value)
            run.finished_at = now()
            run.seconds = round(run.seconds + (run.finished_at - started).total_seconds(), 1)
        if outcome.get("status") == "failed":
            events.add(run_id, "failed", message=outcome["error"])
        else:
            _record(run_id)
        events.add(run_id, "finished", status=outcome.get("status"))
        with _lock:
            _working.discard(run_id)


def work(run_id: str, given, wait: bool = False) -> None:
    with _lock:
        if run_id in _working:
            raise HTTPException(409, "This assessment is already running.")
        _working.add(run_id)
    if wait:
        _work(run_id, given)
    else:
        threading.Thread(target=_work, args=(run_id, given), daemon=True).start()


def begin(run_id: str, wait: bool = False) -> None:
    with session() as s:
        run = s.get(Assessment, run_id)
    work(run_id, agent.start_state(run_id, run.mode, run.case), wait)


def _move(run_id: str, allowed: tuple[str, ...], to: str, problem: str) -> Assessment:
    """Change the status only if it is what we expect, in one step in the database."""
    with session() as s:
        changed = s.execute(update(Assessment).where(Assessment.id == run_id, Assessment.status.in_(allowed)).values(status=to)).rowcount
        run = s.get(Assessment, run_id)
    if not run:
        raise HTTPException(404, "I can't find that assessment.")
    if not changed:
        raise HTTPException(409, problem)
    return run


def resume(run_id: str, wait: bool = False) -> None:
    run = _move(run_id, ("interrupted", "failed"), "running", "Only a stopped assessment can be continued.")
    state = agent.graph().get_state({"configurable": {"thread_id": run_id}})
    events.add(run_id, "resumed")
    # A run that reached a limit gets a fresh allowance. Everything it learned stays.
    if state.values:
        work(run_id, Command(update={"turns": 0, "returns": 0}, goto=state.next), wait)
    else:
        work(run_id, agent.start_state(run_id, run.mode, run.case), wait)


def submit(run_id: str) -> None:
    run = _move(run_id, ("draft",), "pending", "Only a finished draft can go to the manager.")
    note("Business Analyst", f"Sent “{run.result['headline']}” for approval ({run.tender_ref}).")


def decide(run_id: str, action: str, text: str, wait: bool = False) -> None:
    to = {"approve": "approved", "reject": "rejected", "investigate": "running"}[action]
    run = _move(run_id, ("pending",), to, "This is not waiting for a decision.")
    with session() as s:
        run = s.get(Assessment, run_id)
        run.decisions = [*run.decisions, {"action": action, "note": text, "at": now().isoformat(), "about": run.result["headline"]}]
    events.add(run_id, "decision", action=action, note=text)
    done = {"approve": "Approved", "reject": "Rejected", "investigate": "Asked for more work on"}[action]
    note("Business Manager", f"{done} “{run.result['headline']}” ({run.tender_ref}).")
    answer = Command(resume={"action": action, "note": text})
    if action == "investigate":
        work(run_id, answer, wait)
    else:
        agent.graph().invoke(answer, {"configurable": {"thread_id": run_id}})


def mark_interrupted() -> int:
    """At startup, anything still 'running' was cut off by a restart."""
    with session() as s:
        return s.execute(update(Assessment).where(Assessment.status == "running").values(status="interrupted")).rowcount


def busy() -> bool:
    return bool(_working)


def _record(run_id: str) -> None:
    """Keep a finished scenario run for replay. A live recording is never replaced by an offline one."""
    with session() as s:
        run = s.get(Assessment, run_id)
        if not run.scenario or run.decisions or run.changes != Changes().model_dump():
            return
        old = s.get(Recording, run.scenario)
        if old and old.mode == "live" and run.mode != "live":
            return
        data = {"events": events.after(run_id), "result": run.result, "usage": run.usage, "seconds": run.seconds, "ref": run.tender_ref, "case": run.case}
        s.merge(Recording(scenario=run.scenario, mode=run.mode, recorded_at=now(), data=data))
