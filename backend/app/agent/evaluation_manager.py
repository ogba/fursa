"""Start, continue and decide evaluations. The API calls these functions.

An evaluation takes a minute or more, and a web request can't wait that long. So each evaluation works
in its own thread, and the screen follows it through the saved events.

The status of an evaluation:

    running -> waiting -> approved or rejected
       |          |
       |          +-> running again ("look again")
       +-> stopped -> running again ("Continue")

How the functions work together:

    api/runs.py -> start_evaluation()        \
                -> continue_evaluation()      > _start_agent() -> _run_agent_and_save_outcome() -> _run_graph()
                -> apply_manager_decision()  /     (thread)          (saves the result)            (graph.py)
"""

import logging
import threading

from fastapi import HTTPException
from langgraph.types import Command

from ..config import settings
from ..database import evaluation_store, event_store, tender_store
from ..database.tables import current_time
from ..mcp.client import McpServerDown
from ..tracing import recorder, trace_content, trace_steps
from .errors import AgentStopped
from .graph import get_agent
from .state import create_initial_state

logger = logging.getLogger("fursa")

_working_evaluation_ids: set[str] = set()  # the evaluations that have a thread now
_working_evaluations_lock = threading.Lock()  # only one thread at a time may change the set above

STATUS_AFTER_DECISION = {"approve": "approved", "reject": "rejected", "look_again": "running"}


# ---- What the API can do ----------------------------------------------------------


def create_evaluation(tender_id: str, execution_mode: str) -> str:
    """Save a new evaluation and return its id.

    execution_mode is "live" (AI model) or "offline" (built-in rules).
    The API calls start_evaluation() with this id right after.
    """
    # Refuse what can't work, before anything is saved
    if execution_mode == "live" and not settings().openai_key_is_set:
        raise HTTPException(
            409, "There is no OpenAI key. Add OPENAI_API_KEY to the .env file, or use the built-in rules."
        )
    try:
        tender_store.get_tender(tender_id)
    except ValueError as error:
        raise HTTPException(404, "I can't find that tender.") from error
    return evaluation_store.create_evaluation(tender_id, execution_mode)


def start_evaluation(evaluation_id: str, wait_until_finished: bool = False) -> None:
    """Start the agent from the beginning.

    wait_until_finished=True is for the tests: the function returns when the agent is done.
    """
    # Step 1: Create the first memory of the agent (see state.py)
    evaluation = evaluation_store.get_evaluation(evaluation_id)
    initial_state = create_initial_state(evaluation_id, evaluation.execution_mode, evaluation.tender_id)

    # Step 2: Start the graph with it
    first_message = initial_state["conversation_history"][0]["content"]
    trace_title = f"Evaluation · {evaluation.tender_id}"
    _start_agent(evaluation_id, initial_state, trace_title, first_message, wait_until_finished)


def continue_evaluation(evaluation_id: str, wait_until_finished: bool = False) -> None:
    """Go on after a stop. The finished steps are saved, so the agent does not repeat them."""
    _change_status(evaluation_id, "stopped", "running", "Only a stopped run can continue.")

    # Step 1: Read what LangGraph saved
    agent = get_agent()
    saved_state = agent.get_state(_get_langgraph_config(evaluation_id))
    if not saved_state.values:  # it stopped before the first step was saved
        start_evaluation(evaluation_id, wait_until_finished)
        return

    # Step 2: Save a new checkpoint: the same next step, and both counts start again.
    # The person chose to go on, so the agent gets its full number of turns and attempts back.
    # (as_node only says who writes this update. "goto" decides what runs next)
    reset_counts = Command(update={"agent_iteration_count": 0, "validation_rejection_count": 0}, goto=saved_state.next)
    agent.update_state(_get_langgraph_config(evaluation_id), reset_counts, as_node="you_decide")

    # Step 3: Start the graph again from there
    stop_reason = f"It stopped because: {evaluation_store.get_evaluation(evaluation_id).error_message}"
    go_on_from_checkpoint = None  # LangGraph understands None as: use the saved state
    _start_agent(evaluation_id, go_on_from_checkpoint, "Continued after a stop", stop_reason, wait_until_finished)


def apply_manager_decision(evaluation_id: str, action: str, note: str, wait_until_finished: bool = False) -> None:
    """The manager decides: "approve", "reject" or "look_again". This is the human in the loop."""
    # Step 1: Save the decision. _change_status refuses a second click
    new_status = STATUS_AFTER_DECISION[action]
    _change_status(evaluation_id, "waiting", new_status, "This run is not waiting for a decision.")
    evaluation = evaluation_store.add_manager_decision(evaluation_id, action, note)
    event_store.save_event(evaluation_id, "decision", action=action, note=note)

    # Step 2: Record it in Langfuse
    tender = tender_store.get_tender(evaluation.tender_id)
    trace_steps.record_manager_decision(evaluation, tender, action, note)

    # Step 3: Wake up the graph. It waits inside interrupt() in graph.py, and resume= is what interrupt() returns
    decision_for_graph = Command(resume={"action": action, "note": note})
    if action == "look_again":
        _start_agent(evaluation_id, decision_for_graph, "Further investigation", note, wait_until_finished)
    else:
        get_agent().invoke(decision_for_graph, _get_langgraph_config(evaluation_id))  # the graph only has to end


def is_any_evaluation_working() -> bool:
    """Is any agent thread active now? The reset uses this."""
    return bool(_working_evaluation_ids)


# ---- The work, in its own thread ------------------------------------------------------


def _start_agent(
    evaluation_id: str, graph_input, trace_title: str, trace_request: str, wait_until_finished: bool
) -> None:
    """Start the graph in a new thread.

    graph_input     a first state, a decision of the manager, or None to go on from the checkpoint
    trace_title     the name of this part in Langfuse
    trace_request   what the agent was asked to do, for Langfuse
    """
    # Step 1: Only one thread for each evaluation. Two would write into the same saved state
    with _working_evaluations_lock:
        if evaluation_id in _working_evaluation_ids:
            raise HTTPException(409, "The agent is already working on this.")
        _working_evaluation_ids.add(evaluation_id)

    # Step 2: Start the work. daemon=True: the server can stop without waiting for the thread
    agent_arguments = (evaluation_id, graph_input, trace_title, trace_request)
    if wait_until_finished:
        _run_agent_and_save_outcome(*agent_arguments)
    else:
        threading.Thread(target=_run_agent_and_save_outcome, args=agent_arguments, daemon=True).start()


def _run_agent_and_save_outcome(evaluation_id: str, graph_input, trace_title: str, trace_request: str) -> None:
    """Run the graph until it waits for the manager or stops, and save how it ended.

    Nobody waits for this thread. So every error must end here, as a message that the screen can show.
    """
    # Step 1: Run the graph
    started_at = current_time()
    error_message = ""
    try:
        final_recommendation = _run_graph(evaluation_id, graph_input, trace_title, trace_request)
    except (AgentStopped, McpServerDown) as error:
        error_message = str(error)  # our own errors are written for people
    except Exception:
        logger.exception("evaluation %s stopped", evaluation_id)
        error_message = "Something broke on our side. The steps so far are saved. Press Continue to try again."

    # Step 2: Save the result, or the reason why it stopped
    try:
        working_seconds = (current_time() - started_at).total_seconds()
        if error_message:
            evaluation_store.save_as_stopped(evaluation_id, error_message, working_seconds)
            event_store.save_event(evaluation_id, "stopped", message=error_message)
        else:
            evaluation_store.save_as_waiting(evaluation_id, final_recommendation, working_seconds)
            event_store.save_event(evaluation_id, "node", node="you_decide")
    finally:
        # Step 3: This evaluation has no thread any more, also if saving failed
        with _working_evaluations_lock:
            _working_evaluation_ids.discard(evaluation_id)
        recorder.send_now()


def _run_graph(evaluation_id: str, graph_input, trace_title: str, trace_request: str) -> dict:
    """Run the graph, record it in Langfuse, and return the accepted answer.

    invoke() is LangGraph's function to run a graph. It returns when the graph waits for the manager.
    """
    evaluation = evaluation_store.get_evaluation(evaluation_id)
    tender = tender_store.get_tender(evaluation.tender_id)
    with (
        recorder.record_evaluation(evaluation_id, tender, evaluation.analysis_number, evaluation.execution_mode),
        trace_steps.open_part_of_evaluation(evaluation, tender, trace_title, trace_request) as trace_step,
    ):
        is_new_evaluation = isinstance(graph_input, dict)
        if is_new_evaluation:
            trace_steps.record_input(evaluation_id, graph_input, tender)
        final_state = get_agent().invoke(graph_input, _get_langgraph_config(evaluation_id))
        final_recommendation = final_state["final_recommendation"]
        trace_step.update(output=recorder.prepare(trace_content.summarize_recommendation, final_recommendation))
    return final_recommendation


# ---- Small helpers -------------------------------------------------------------------------


def _get_langgraph_config(evaluation_id: str) -> dict:
    """Tells LangGraph which saved evaluation we mean. LangGraph calls it a "thread".

    recursion_limit is LangGraph's own limit of steps. Our limits (agent_max_turns) stop the agent before that.
    """
    return {"configurable": {"thread_id": evaluation_id}, "recursion_limit": 100}


def _change_status(evaluation_id: str, expected_status: str, new_status: str, error_message: str) -> None:
    """Change the status, or answer with an error: 404 = no such evaluation, 409 = it has another status."""
    if evaluation_store.change_status(evaluation_id, expected_status, new_status):
        return
    if evaluation_store.get_evaluation(evaluation_id) is None:
        raise HTTPException(404, error_message)
    raise HTTPException(409, error_message)
