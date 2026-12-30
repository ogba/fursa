"""The agent as a LangGraph graph. Each box is one function in this file.

    think -> use_tools -> think -> ... -> check -> you_decide
      ^                                     |           |
      +------ the answer is wrong ----------+           |
      +------ "look again" -----------------------------+

    Name of the step   Function in this file         What it does
    think              choose_next_action()          asks the AI model (or the built-in rules) for the next tools
    use_tools          run_requested_tools()         calls them on the MCP server
    check              validate_answer()             compares the answer with what the tools found
    you_decide         wait_for_manager_decision()   waits for a person

The names of the steps are short, because the screen shows them and saved evaluations use them.

Every function gets the state and returns a Command. A Command says two things:
    update   the fields of the state that are new
    goto     the name of the next step

LangGraph saves the state in PostgreSQL after every step. If the server stops, the evaluation continues
from the last finished step.

evaluation_manager.py starts this graph. It reads final_recommendation from the state when the graph waits.
"""

import atexit
import copy
import json
import time
from functools import cache
from typing import Literal

from langgraph.checkpoint.postgres import PostgresSaver
from langgraph.graph import END, StateGraph
from langgraph.graph.state import CompiledStateGraph
from langgraph.types import Command, interrupt
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool
from pydantic import ValidationError

from ..config import settings
from ..database import company_store, evaluation_store, event_store, tender_store
from ..mcp import client as mcp_client
from ..rag import rulebook
from ..tracing import trace_steps
from . import built_in_rules, guardrails
from .answer import SUBMIT_ANSWER_TOOL, FinalAnswer
from .checkpoint_migration import migrate_saved_checkpoints
from .errors import AgentStopped
from .openai_model import ask_openai_for_next_action
from .state import AgentState
from .tool_evidence import record_tool_result

# ---- Step "think" ----------------------------------------------------------------


def choose_next_action(state: AgentState) -> Command[Literal["use_tools", "check"]]:
    """Choose the next tools. If the agent hands in its answer, go to the check."""
    # An AI model could go round in circles for ever. The limit also protects our OpenAI credit
    maximum_iterations = settings().agent_max_turns
    if state["agent_iteration_count"] >= maximum_iterations:
        raise AgentStopped(f"The agent did not finish within {maximum_iterations} turns, so I stopped it.")
    _show_step_on_screen(state, "think")

    # Step 1: Ask the AI model (or the built-in rules) what to do next
    next_action = get_next_action(state)
    evaluation_store.add_token_usage(state["evaluation_id"], next_action["token_usage"])

    # Step 2: Read which tools it chose
    new_conversation_items = next_action["new_conversation_items"]
    requested_tool_calls = []
    for item in new_conversation_items:
        if item.get("type") == "function_call":  # there can also be other items, such as the model's reasoning
            requested_tool_calls.append(item)
    if not requested_tool_calls:
        raise AgentStopped("The model answered without using a tool. Press Continue to try again.")

    # Step 3: Go on. The answer must come alone, because other results could still change it
    agent_submits_answer = len(requested_tool_calls) == 1 and requested_tool_calls[0]["name"] == SUBMIT_ANSWER_TOOL
    if agent_submits_answer:
        next_step = "check"
    else:
        next_step = "use_tools"
    return Command(
        update={
            "conversation_history": state["conversation_history"] + new_conversation_items,
            "agent_iteration_count": state["agent_iteration_count"] + 1,
            "manager_investigation_request": "",  # the agent has seen it now
        },
        goto=next_step,
    )


def get_next_action(state: AgentState) -> dict:
    """Ask the AI model or the built-in rules. Both answer in the same format, so the graph treats them the same.

    Returns {"new_conversation_items": [tool calls], "token_usage": {tokens}}.
    """
    evaluation_id = state["evaluation_id"]
    conversation_history = state["conversation_history"]

    if state["execution_mode"] == "live":
        return ask_openai_for_next_action(conversation_history, evaluation_id)

    investigation_request = state["manager_investigation_request"]
    tool_calls = built_in_rules.choose_tool_calls(
        state["tender_and_company_context"], state["tool_evidence"], investigation_request
    )
    trace_steps.record_built_in_rules(evaluation_id, conversation_history, investigation_request, tool_calls)
    return {"new_conversation_items": tool_calls, "token_usage": {}}  # no AI model, so no tokens


# ---- Step "use_tools" --------------------------------------------------------------


def run_requested_tools(state: AgentState) -> Command[Literal["think"]]:
    """Call every tool that the agent asked for, and add the results to the conversation.

    The requests come from the step "think". The next "think" reads the results.
    """
    _show_step_on_screen(state, "use_tools")

    # We change a copy. If a tool call fails in the middle, the saved state is still correct
    updated_evidence = copy.deepcopy(state["tool_evidence"])
    tool_result_messages = []
    for tool_call in _find_unanswered_tool_calls(state["conversation_history"]):
        tool_result = _run_tool_call(state, tool_call, updated_evidence)
        tool_result_messages.append(_create_tool_result_message(tool_call, tool_result))
    return Command(
        update={
            "conversation_history": state["conversation_history"] + tool_result_messages,
            "tool_evidence": updated_evidence,
        },
        goto="think",
    )


def _run_tool_call(state: AgentState, tool_call: dict, updated_evidence: dict) -> dict:
    """One tool call, from the request of the model to the result.

    It also writes the result into updated_evidence. The guardrails compare the answer with it later.
    """
    evaluation_id = state["evaluation_id"]
    tool_call_id = tool_call["call_id"]
    tool_name = tool_call["name"]
    started_at = time.monotonic()

    # Step 1: Read the input that the model chose
    arguments = _read_tool_arguments(tool_call)
    reason = arguments.pop("why", "")

    # Step 2: Show the call on the screen
    event_store.save_event(evaluation_id, "tool_call", call=tool_call_id, tool=tool_name, why=reason, args=arguments)

    # Step 3: Call the tool through MCP, and save the result as evidence
    with trace_steps.open_tool_call(evaluation_id, tool_call_id, tool_name, reason, arguments) as trace_step:
        try:
            _refuse_unknown_tool(tool_name)
            tender_id = state["tender_and_company_context"]["tender_id"]
            tool_result = mcp_client.call_tool(tool_name, arguments, tender_id)
            tool_result = record_tool_result(updated_evidence, tool_name, arguments, tool_result)
            tool_succeeded = True
        except mcp_client.ToolCallError as error:
            # A wrong input is not the end. The agent reads the message and tries again
            tool_result = {"error": str(error)}
            tool_succeeded = False
            trace_steps.add_warning(trace_step, str(error))
        trace_step.update(output=tool_result)
    duration_seconds = round(time.monotonic() - started_at, 2)

    # Step 4: Show the result on the screen
    _pause_so_people_can_follow(state)
    event_store.save_event(
        evaluation_id,
        "tool_result",
        call=tool_call_id,
        tool=tool_name,
        ok=tool_succeeded,
        result=tool_result,
        seconds=duration_seconds,
    )
    return tool_result


def _read_tool_arguments(tool_call: dict) -> dict:
    """The input of a tool. The model sends it as JSON text, and we need a dictionary."""
    try:
        return json.loads(tool_call["arguments"])
    except ValueError:
        return {}  # the tool will say which input is missing


def _refuse_unknown_tool(tool_name: str) -> None:
    """Raise an error if this is not a tool of the MCP server. The model reads the message and tries again."""
    if tool_name == SUBMIT_ANSWER_TOOL:
        raise mcp_client.ToolCallError("Hand in the answer on its own, after you have read the other results.")
    known_tool_names = [tool["name"] for tool in mcp_client.list_tools()]
    if tool_name not in known_tool_names:
        raise mcp_client.ToolCallError(f"There is no tool called {tool_name}.")


# ---- Step "check" --------------------------------------------------------------------


def validate_answer(state: AgentState) -> Command[Literal["think", "you_decide"]]:
    """Compare the answer with the evidence. A good answer goes to the person, a wrong one goes back."""
    _show_step_on_screen(state, "check")

    # Step 1: Read the answer
    submit_tool_call = _find_unanswered_tool_calls(state["conversation_history"])[0]
    submitted_answer = json.loads(submit_tool_call["arguments"])
    submitted_answer.pop("why", None)

    # Step 2: Check it
    tender = tender_store.get_tender(state["tender_and_company_context"]["tender_id"])
    requirements = tender_store.get_requirements(tender)
    problems = _find_problems(state, requirements, submitted_answer)
    trace_steps.record_guardrails(state, requirements, submitted_answer, problems)

    # Step 3: Send it back, or accept it
    if problems:
        return _reject_answer(state, submit_tool_call, problems)
    return _accept_answer(state, submit_tool_call, requirements, FinalAnswer.model_validate(submitted_answer))


def _find_problems(state: AgentState, requirements: list[dict], submitted_answer: dict) -> list[str]:
    """Everything that is wrong with the answer. An empty list means: the answer is good."""
    try:
        answer = FinalAnswer.model_validate(submitted_answer)  # first the shape: are all fields there?
    except ValidationError as error:
        return guardrails.describe_format_problems(error)
    return guardrails.find_answer_problems(requirements, state["tool_evidence"], answer)  # then the content


def _reject_answer(state: AgentState, submit_tool_call: dict, problems: list[str]) -> Command:
    """The agent gets the list of problems and tries again, but not for ever. This is the correction loop."""
    event_store.save_event(state["evaluation_id"], "returned", problems=problems)

    # Step 1: Stop after too many wrong answers. A person should look at it then
    rejection_count = state["validation_rejection_count"] + 1
    maximum_rejections = settings().agent_max_returns
    if rejection_count >= maximum_rejections:
        raise AgentStopped(
            f"The answer failed its checks {maximum_rejections} times, so I did not accept it. "
            f"Last problem: {problems[0]}"
        )

    # Step 2: The problems are the "result" of submit_answer, so the model reads them in its next turn
    rejection_message = _create_tool_result_message(submit_tool_call, {"accepted": False, "problems": problems})
    return Command(
        update={
            "conversation_history": state["conversation_history"] + [rejection_message],
            "validation_rejection_count": rejection_count,
        },
        goto="think",
    )


def _accept_answer(state: AgentState, submit_tool_call: dict, requirements: list[dict], answer: FinalAnswer) -> Command:
    """Save the answer as the final recommendation, and go to the manager."""
    final_recommendation = _create_final_recommendation(answer, requirements, state["tool_evidence"])
    event_store.save_event(state["evaluation_id"], "accepted", decision=answer.decision)
    trace_steps.record_recommendation(state["evaluation_id"], final_recommendation, state["tool_evidence"])

    acceptance_message = _create_tool_result_message(submit_tool_call, {"accepted": True})
    return Command(
        update={
            "conversation_history": state["conversation_history"] + [acceptance_message],
            "final_recommendation": final_recommendation,
        },
        goto="you_decide",
    )


def _create_final_recommendation(answer: FinalAnswer, requirements: list[dict], tool_evidence: dict) -> dict:
    """The answer, with everything that the result page shows next to it.

    The numbers come from the evidence and the company data, never from the text of the model.
    The names "needs", "cost" and "ways" are a part of the API: the screens use them.
    """
    # Step 1: Put the full text of the rule next to each quote
    quotes_with_rules = []
    for quote in answer.quotes:
        rule = rulebook.load_rules()[quote.rule_id]
        quotes_with_rules.append(
            {
                "rule_id": quote.rule_id,
                "quote": quote.quote,
                "title": rule["title"],
                "title_ar": rule["title_ar"],
                "text": rule["text"],
                "text_ar": rule["text_ar"],
            }
        )

    # Step 2: Show the ways to deliver only if the agent compared them
    calculations = tool_evidence["calculations"]
    delivery_options = []
    if tool_evidence["delivery_options_compared"]:
        delivery_options = list(calculations.values())

    # Step 3: Put everything together. "a | b" joins two dictionaries, and b wins if both have a field
    return answer.model_dump() | {
        "needs": requirements,
        "cost": calculations.get(answer.cost_id),
        "ways": delivery_options,
        "win_chance": tool_evidence["win_prediction"],
        "partner": company_store.find_partner_by_id(company_store.get_company(), answer.partner_id),
        "quotes": quotes_with_rules,
    }


# ---- Step "you_decide" (human in the loop) -----------------------------------------------


def wait_for_manager_decision(state: AgentState) -> Command[Literal["think", "__end__"]]:
    """Wait here, for minutes or for weeks, until the manager decides.

    interrupt() stops the graph and saves it. Nothing runs while it waits. When the manager decides,
    evaluation_manager.apply_manager_decision() starts the graph again, and interrupt() returns the decision.
    """
    manager_decision = interrupt(state["final_recommendation"]["decision"])

    # "Approve" and "reject" end the work. The decision itself is already saved
    if manager_decision["action"] != "look_again":
        return Command(goto=END)

    # "Look again": the request goes into the conversation, and both counts start again
    investigation_request = manager_decision["note"]
    request_message = {"role": "user", "content": f"Look into this before I decide: {investigation_request}"}
    return Command(
        update={
            "conversation_history": state["conversation_history"] + [request_message],
            "manager_investigation_request": investigation_request,
            "agent_iteration_count": 0,
            "validation_rejection_count": 0,
        },
        goto="think",
    )


# ---- Small helpers --------------------------------------------------------------------------


def _show_step_on_screen(state: AgentState, step_name: str) -> None:
    """Save an event. The screen reads the events all the time (stream_events in api/runs.py)."""
    event_store.save_event(state["evaluation_id"], "node", node=step_name)
    _pause_so_people_can_follow(state)


def _pause_so_people_can_follow(state: AgentState) -> None:
    """The built-in rules are very fast. A short pause lets a person follow them."""
    if state["execution_mode"] == "offline":
        time.sleep(settings().agent_step_seconds)


def _find_unanswered_tool_calls(conversation_history: list[dict]) -> list[dict]:
    """The tool calls that have no result yet. Those are the ones from the last "think" step."""
    answered_call_ids = set()
    for item in conversation_history:
        if item.get("type") == "function_call_output":
            answered_call_ids.add(item["call_id"])

    unanswered_tool_calls = []
    for item in conversation_history:
        if item.get("type") == "function_call" and item["call_id"] not in answered_call_ids:
            unanswered_tool_calls.append(item)
    return unanswered_tool_calls


def _create_tool_result_message(tool_call: dict, tool_result: dict) -> dict:
    """The result of a tool, in OpenAI's format. The call_id tells the model which call it belongs to."""
    return {
        "type": "function_call_output",
        "call_id": tool_call["call_id"],
        "output": json.dumps(tool_result, ensure_ascii=False),
    }


# ---- Put the graph together --------------------------------------------------------------------


@cache  # build it once, and use it for every evaluation
def get_agent() -> CompiledStateGraph:
    """The finished graph, ready to run. evaluation_manager.py uses it."""
    # Step 1: Connect to PostgreSQL, where LangGraph saves the state after every step (a "checkpoint")
    connection_pool = ConnectionPool(
        settings().database_url,
        min_size=1,
        max_size=8,
        open=True,
        kwargs={"autocommit": True, "prepare_threshold": 0, "row_factory": dict_row},  # the saver needs these
    )
    atexit.register(connection_pool.close)
    checkpoint_saver = PostgresSaver(connection_pool)
    checkpoint_saver.setup()  # creates its tables the first time
    with connection_pool.connection() as connection:
        migrate_saved_checkpoints(connection)  # evaluations that were saved with older field names

    # Step 2: Add the four steps. There are no fixed arrows: each step chooses the next one with goto
    workflow = StateGraph(AgentState)
    workflow.add_node("think", choose_next_action)
    workflow.add_node("use_tools", run_requested_tools)
    workflow.add_node("check", validate_answer)
    workflow.add_node("you_decide", wait_for_manager_decision)
    workflow.set_entry_point("think")

    # Step 3: Make it ready to run
    return workflow.compile(checkpointer=checkpoint_saver)
