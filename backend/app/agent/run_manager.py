"""Start, continue and decide runs. The API calls these functions.

A run takes a minute or more, and a web request can't wait that long. So each run works in its
own thread, and the screen follows it through the saved events.

The status of a run:

    running -> waiting -> approved or rejected
       |          |
       |          +-> running again ("look again")
       +-> stopped -> running again ("Continue")
"""

import logging
import threading
from datetime import datetime

from fastapi import HTTPException
from langgraph.types import Command

from ..config import settings
from ..database import event_store, run_store, tender_store
from ..database.tables import Run, current_time
from ..mcp.client import McpServerDown
from ..tracing import recorder, trace_content
from .errors import AgentStopped
from .graph import get_agent
from .state import create_start_state

log = logging.getLogger("fursa")

_working_runs: set[str] = set()  # the runs that have a thread now
_lock = threading.Lock()  # only one thread at a time may change _working_runs

STATUS_AFTER_DECISION = {"approve": "approved", "reject": "rejected", "look_again": "running"}


# ---- What the API can do ----------------------------------------------------------


def create_run(tender_id: str, mode: str) -> str:
    """Save a new run and return its id. mode is "live" (AI model) or "offline" (built-in rules)."""
    if mode == "live" and not settings().live_ready:
        raise HTTPException(
            409, "There is no OpenAI key. Add OPENAI_API_KEY to the .env file, or use the built-in rules."
        )
    try:
        tender_store.get_tender(tender_id)
    except ValueError as error:
        raise HTTPException(404, "I can't find that tender.") from error
    return run_store.add_run(tender_id, mode)


def begin_run(run_id: str, wait: bool = False) -> None:
    """Start the agent from the beginning. wait=True is for the tests: it returns when the agent is done."""
    run = run_store.get_run(run_id)
    start_state = create_start_state(run_id, run.mode, run.tender_id)
    request = start_state["items"][0]["content"]
    _start_work(run_id, start_state, f"Evaluation · {run.tender_id}", request, wait)


def continue_run(run_id: str, wait: bool = False) -> None:
    """Go on after a stop. The finished steps are saved, so the agent does not repeat them."""
    _change_status(run_id, "stopped", "running", "Only a stopped run can continue.")
    agent = get_agent()
    saved = agent.get_state(_thread_config(run_id))
    if not saved.values:  # it stopped before the first step was saved
        begin_run(run_id, wait)
        return

    # Save a new checkpoint: the same next step, with a fresh allowance of turns.
    # (as_node only says who writes this update. "goto" decides what runs next)
    fresh_allowance = Command(update={"turns": 0, "returns": 0}, goto=saved.next)
    agent.update_state(_thread_config(run_id), fresh_allowance, as_node="you_decide")

    reason = f"It stopped because: {run_store.get_run(run_id).error}"
    _start_work(run_id, None, "Continued after a stop", reason, wait)  # None means: go on from the checkpoint


def decide(run_id: str, action: str, note: str, wait: bool = False) -> None:
    """The person decides: "approve", "reject" or "look_again". This is the human in the loop."""
    _change_status(run_id, "waiting", STATUS_AFTER_DECISION[action], "This run is not waiting for a decision.")
    run = run_store.add_decision(run_id, action, note)
    event_store.add_event(run_id, "decision", action=action, note=note)
    _record_decision(run, action, note)

    # The graph waits inside interrupt(). resume= is what interrupt() returns there
    decision = Command(resume={"action": action, "note": note})
    if action == "look_again":
        _start_work(run_id, decision, "Further investigation", note, wait)
    else:
        get_agent().invoke(decision, _thread_config(run_id))  # the graph only has to end


def any_run_is_working() -> bool:
    return bool(_working_runs)


# ---- The work, in its own thread ------------------------------------------------------


def _start_work(run_id: str, graph_input, title: str, request: str, wait: bool) -> None:
    """Start the graph in a new thread. title and request are for the Langfuse record."""
    with _lock:
        if run_id in _working_runs:
            raise HTTPException(409, "The agent is already working on this.")
        _working_runs.add(run_id)

    if wait:
        _work(run_id, graph_input, title, request)
    else:
        threading.Thread(target=_work, args=(run_id, graph_input, title, request), daemon=True).start()


def _work(run_id: str, graph_input, title: str, request: str) -> None:
    """Run the graph until it waits for a person or stops, and save how it ended."""
    started_at = current_time()
    error_message = ""
    try:
        result = _run_graph(run_id, graph_input, title, request)
    except (AgentStopped, McpServerDown) as error:
        error_message = str(error)  # our own errors are written for people
    except Exception:
        log.exception("run %s stopped", run_id)
        error_message = "Something broke on our side. The steps so far are saved. Press Continue to try again."

    try:
        seconds = (current_time() - started_at).total_seconds()
        if error_message:
            run_store.save_stopped(run_id, error_message, seconds)
            event_store.add_event(run_id, "stopped", message=error_message)
        else:
            run_store.save_waiting(run_id, result, seconds)
            event_store.add_event(run_id, "node", node="you_decide")
    finally:
        with _lock:
            _working_runs.discard(run_id)
        recorder.send_now()


def _run_graph(run_id: str, graph_input, title: str, request: str) -> dict:
    """Run the graph, record it in Langfuse, and return the accepted answer."""
    run = run_store.get_run(run_id)
    tender = tender_store.get_tender(run.tender_id)
    with recorder.record_run(run_id, tender, run.number, run.mode):
        shown_input = {
            "request": request,
            "tender": recorder.prepare(trace_content.tender_card, tender),
            "mode": run.mode,
        }
        full_title = recorder.title_with_detail(title, tender["title"])
        with recorder.record_step(full_title, "agent", shown_input, run_id=run_id) as step:
            is_new_run = isinstance(graph_input, dict)
            if is_new_run:
                step_number = event_store.next_step_number(run_id)
                run_input = recorder.prepare(trace_content.run_input, graph_input, tender)
                recorder.record_finished_step(f"{step_number} · Input · request and tender", "span", run_input)

            state = get_agent().invoke(graph_input, _thread_config(run_id))
            step.update(output=recorder.prepare(trace_content.recommendation, state["result"]))
    return state["result"]


# ---- Small helpers -------------------------------------------------------------------------


def _thread_config(run_id: str) -> dict:
    """Tells LangGraph which saved run we mean. LangGraph calls one saved run a "thread"."""
    return {"configurable": {"thread_id": run_id}, "recursion_limit": 100}


def _change_status(run_id: str, expected: str, new: str, problem: str) -> None:
    if run_store.change_status(run_id, expected, new):
        return
    run_exists = run_store.get_run(run_id) is not None
    raise HTTPException(409 if run_exists else 404, problem)


def _record_decision(run: Run, action: str, note: str) -> None:
    """Show the decision in Langfuse: what the person saw, what they chose, and how long it took."""
    answer_times = [event["at"] for event in event_store.list_events(run.id) if event["kind"] == "accepted"]
    seconds_waited = (current_time() - datetime.fromisoformat(answer_times[-1])).total_seconds()

    with recorder.record_run(run.id, tender_store.get_tender(run.tender_id), run.number, run.mode):
        step_number = event_store.next_step_number(run.id)
        title = f"{step_number} · Human decision · {trace_content.DECISION_NAMES[action]}"
        shown_input = {"the_person_saw": recorder.prepare(trace_content.recommendation, run.result)}
        with recorder.record_step(title, "span", shown_input, run_id=run.id) as step:
            step.update(
                output={"decision": action, "note": note},
                metadata={"seconds_until_the_decision": round(seconds_waited)},
            )
        recorder.save_score(run.id, "your_decision", action, note)
    recorder.send_now()
