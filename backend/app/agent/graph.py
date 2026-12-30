"""The agent as a LangGraph graph. Each box is one function in this file.

    think -> use_tools -> think -> ... -> check -> you_decide
      ^                                     |           |
      +------ the answer is wrong ----------+           |
      +------ "look again" -----------------------------+

    think       chooses the next tools (the AI model, or the built-in rules)
    use_tools   calls them on the MCP server
    check       compares the answer with what the tools found
    you_decide  waits for a person

Every function gets the state and returns a Command. A Command says two things:
    update   the fields of the state that are new
    goto     the next function

LangGraph saves the state in PostgreSQL after every step. If the server stops, the run continues
from the last finished step.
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
from ..database import company_store, event_store, run_store, tender_store
from ..mcp import client as mcp_client
from ..rag import rulebook
from ..tracing import privacy, recorder, trace_content
from . import guardrails, notebook
from .answer import SUBMIT_ANSWER, Answer
from .errors import AgentStopped
from .next_step import choose_next_step
from .state import AgentState

# ---- Step "think" ----------------------------------------------------------------


def think(state: AgentState) -> Command[Literal["use_tools", "check"]]:
    """Choose the next tools. If the agent hands in its answer, go to the check."""
    turn_limit = settings().agent_max_turns
    if state["turns"] >= turn_limit:
        raise AgentStopped(f"The agent did not finish within {turn_limit} turns, so I stopped it.")
    _show_on_screen(state, "think")

    # Step 1: Ask the AI model (or the built-in rules) what to do next
    step_number = event_store.next_step_number(state["run_id"])
    next_step = choose_next_step(state, step_number)
    run_store.add_usage(state["run_id"], next_step["usage"])

    # Step 2: Read which tools it chose
    tool_calls = [item for item in next_step["items"] if item.get("type") == "function_call"]
    if not tool_calls:
        raise AgentStopped("The model answered without using a tool. Press Continue to try again.")

    # Step 3: Go on. The answer must come alone, because other results could still change it
    hands_in_answer = len(tool_calls) == 1 and tool_calls[0]["name"] == SUBMIT_ANSWER
    return Command(
        update={"items": state["items"] + next_step["items"], "turns": state["turns"] + 1, "question": ""},
        goto="check" if hands_in_answer else "use_tools",
    )


# ---- Step "use_tools" --------------------------------------------------------------


def use_tools(state: AgentState) -> Command[Literal["think"]]:
    """Call every tool that the agent asked for, and add the results to the conversation."""
    _show_on_screen(state, "use_tools")

    # We change a copy. If a tool call fails in the middle, the saved state is still correct
    new_notebook = copy.deepcopy(state["book"])
    tool_results = []
    for tool_call in _open_tool_calls(state["items"]):
        result = _run_tool_call(state, tool_call, new_notebook)
        tool_results.append(_create_tool_result(tool_call, result))
    return Command(update={"items": state["items"] + tool_results, "book": new_notebook}, goto="think")


def _run_tool_call(state: AgentState, tool_call: dict, new_notebook: dict) -> dict:
    """One tool call, from the request of the model to the result."""
    run_id = state["run_id"]
    call_id = tool_call["call_id"]
    tool = tool_call["name"]
    started_at = time.monotonic()

    # Step 1: Read the input that the model chose
    arguments = _read_arguments(tool_call)
    why = arguments.pop("why", "")

    # Step 2: Show the call on the screen
    event_store.add_event(run_id, "tool_call", call=call_id, tool=tool, why=why, args=arguments)
    title = f"{event_store.next_step_number(run_id)} · Tool · {tool}"
    if arguments.get("requirement_id"):
        title += f" ({arguments['requirement_id']})"

    # Step 3: Call the tool through MCP, and write the result in the notebook
    with recorder.record_step(title, "tool", arguments, metadata={"why": why, "call_id": call_id}) as step:
        try:
            _refuse_unknown_tool(tool)
            result = mcp_client.call_tool(tool, arguments, state["case"]["tender_id"])
            result = notebook.write_result(new_notebook, tool, arguments, result)
            succeeded = True
        except mcp_client.ToolCallError as error:
            # A wrong input is not the end. The agent reads the message and tries again
            result = {"error": str(error)}
            succeeded = False
            step.update(level="WARNING", status_message=privacy.clean_text(str(error)))
        step.update(output=result)
    seconds = round(time.monotonic() - started_at, 2)

    # Step 4: Show the result on the screen
    _pause_for_person(state)
    event_store.add_event(run_id, "tool_result", call=call_id, tool=tool, ok=succeeded, result=result, seconds=seconds)
    return result


def _read_arguments(tool_call: dict) -> dict:
    try:
        return json.loads(tool_call["arguments"])
    except ValueError:
        return {}  # the tool will say which input is missing


def _refuse_unknown_tool(tool: str) -> None:
    if tool == SUBMIT_ANSWER:
        raise mcp_client.ToolCallError("Hand in the answer on its own, after you have read the other results.")
    known_tools = [known["name"] for known in mcp_client.list_tools()]
    if tool not in known_tools:
        raise mcp_client.ToolCallError(f"There is no tool called {tool}.")


# ---- Step "check" --------------------------------------------------------------------


def check(state: AgentState) -> Command[Literal["think", "you_decide"]]:
    """Compare the answer with the notebook. A good answer goes to the person, a wrong one goes back."""
    _show_on_screen(state, "check")

    # Step 1: Read the answer
    tool_call = _open_tool_calls(state["items"])[0]
    submitted = json.loads(tool_call["arguments"])
    submitted.pop("why", None)

    # Step 2: Check it
    requirements = tender_store.get_requirements(tender_store.get_tender(state["case"]["tender_id"]))
    answer, problems = _run_guardrails(state, requirements, submitted)

    # Step 3: Send it back, or accept it
    if problems:
        return _send_answer_back(state, tool_call, problems)
    return _accept_answer(state, tool_call, requirements, answer)


def _run_guardrails(state: AgentState, requirements: list[dict], submitted: dict) -> tuple[Answer | None, list[str]]:
    """Returns the answer and its problems. No problems means: the answer is good."""
    attempt = state["returns"] + 1
    title = f"{event_store.next_step_number(state['run_id'])} · Guardrail · attempt {attempt}"
    shown_input = recorder.prepare(trace_content.answer_and_evidence, requirements, state["book"], submitted)
    metadata = {"what_is_checked": guardrails.WHAT_IS_CHECKED}

    with recorder.record_step(title, "guardrail", shown_input, metadata=metadata) as step:
        answer = None
        try:
            answer = Answer.model_validate(submitted)  # first the shape: are all fields there?
            problems = guardrails.find_problems(requirements, state["book"], answer)  # then the content
        except ValidationError as error:
            problems = guardrails.describe_format_problems(error)

        step.update(output={"passed": not problems, "problems": problems})
        if problems:
            first_problem = privacy.clean_text(problems[0])
            step.update(name=f"{title} · failed ({len(problems)})", level="WARNING", status_message=first_problem)
        else:
            step.update(name=f"{title} · passed")
    return answer, problems


def _send_answer_back(state: AgentState, tool_call: dict, problems: list[str]) -> Command:
    """The agent gets the list of problems and tries again, but not for ever."""
    event_store.add_event(state["run_id"], "returned", problems=problems)
    times_returned = state["returns"] + 1
    limit = settings().agent_max_returns
    if times_returned >= limit:
        raise AgentStopped(
            f"The answer failed its checks {limit} times, so I did not accept it. Last problem: {problems[0]}"
        )
    reply = _create_tool_result(tool_call, {"accepted": False, "problems": problems})
    return Command(update={"items": state["items"] + [reply], "returns": times_returned}, goto="think")


def _accept_answer(state: AgentState, tool_call: dict, requirements: list[dict], answer: Answer) -> Command:
    result = _create_result(answer, requirements, state["book"])
    event_store.add_event(state["run_id"], "accepted", decision=answer.decision)

    step_number = event_store.next_step_number(state["run_id"])
    recorder.record_finished_step(
        f"{step_number} · Final recommendation · {answer.decision.replace('_', ' ').upper()}",
        "chain",
        recorder.prepare(trace_content.sources_of_recommendation, result, state["book"]),
        recorder.prepare(trace_content.recommendation, result),
    )
    reply = _create_tool_result(tool_call, {"accepted": True})
    return Command(update={"items": state["items"] + [reply], "result": result}, goto="you_decide")


def _create_result(answer: Answer, requirements: list[dict], notebook_of_run: dict) -> dict:
    """The answer, with everything that the result page shows next to it."""
    quotes = []
    for quote in answer.quotes:
        rule = rulebook.load_rules()[quote.rule_id]
        quotes.append(
            {
                "rule_id": quote.rule_id,
                "quote": quote.quote,
                "title": rule["title"],
                "title_ar": rule["title_ar"],
                "text": rule["text"],
                "text_ar": rule["text_ar"],
            }
        )
    calculations = notebook_of_run["costs"]
    return answer.model_dump() | {
        "needs": requirements,
        "cost": calculations.get(answer.cost_id),
        "ways": list(calculations.values()) if notebook_of_run["compared"] else [],
        "win_chance": notebook_of_run["win_chance"],
        "partner": company_store.find_partner_by_id(company_store.get_company(), answer.partner_id),
        "quotes": quotes,
    }


# ---- Step "you_decide" (human in the loop) -----------------------------------------------


def you_decide(state: AgentState) -> Command[Literal["think", "__end__"]]:
    """Wait here, for minutes or for weeks, until a person decides.

    interrupt() stops the graph and saves it. Nothing runs while it waits. When the person decides,
    run_manager.decide() starts the graph again, and interrupt() returns the decision.
    """
    decision = interrupt(state["result"]["decision"])
    if decision["action"] != "look_again":
        return Command(goto=END)

    # "Look again": the question goes into the conversation, and the agent gets new turns
    question = {"role": "user", "content": f"Look into this before I decide: {decision['note']}"}
    return Command(
        update={"items": state["items"] + [question], "question": decision["note"], "turns": 0, "returns": 0},
        goto="think",
    )


# ---- Small helpers --------------------------------------------------------------------------


def _show_on_screen(state: AgentState, step: str) -> None:
    event_store.add_event(state["run_id"], "node", node=step)
    _pause_for_person(state)


def _pause_for_person(state: AgentState) -> None:
    """The built-in rules are very fast. A short pause lets the person follow them."""
    if state["mode"] == "offline":
        time.sleep(settings().agent_step_seconds)


def _open_tool_calls(conversation: list[dict]) -> list[dict]:
    """The tool calls that have no result yet."""
    answered_ids = set()
    for item in conversation:
        if item.get("type") == "function_call_output":
            answered_ids.add(item["call_id"])

    open_calls = []
    for item in conversation:
        if item.get("type") == "function_call" and item["call_id"] not in answered_ids:
            open_calls.append(item)
    return open_calls


def _create_tool_result(tool_call: dict, result: dict) -> dict:
    """The result of a tool, in OpenAI's format. The call_id tells the model which call it belongs to."""
    return {
        "type": "function_call_output",
        "call_id": tool_call["call_id"],
        "output": json.dumps(result, ensure_ascii=False),
    }


# ---- Put the graph together --------------------------------------------------------------------


@cache  # build it once, and use it for every run
def get_agent() -> CompiledStateGraph:
    # Step 1: Connect to PostgreSQL, where LangGraph saves the state after every step (a "checkpoint")
    connections = ConnectionPool(
        settings().database_url,
        min_size=1,
        max_size=8,
        open=True,
        kwargs={"autocommit": True, "prepare_threshold": 0, "row_factory": dict_row},  # the saver needs these
    )
    atexit.register(connections.close)
    checkpointer = PostgresSaver(connections)
    checkpointer.setup()  # creates its tables the first time

    # Step 2: Add the four steps. There are no fixed arrows: each step chooses the next one with goto
    graph = StateGraph(AgentState)
    graph.add_node("think", think)
    graph.add_node("use_tools", use_tools)
    graph.add_node("check", check)
    graph.add_node("you_decide", you_decide)
    graph.set_entry_point("think")

    # Step 3: Make it ready to run
    return graph.compile(checkpointer=checkpointer)
