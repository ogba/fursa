"""The agent, as a LangGraph graph with four steps.

    think -> use_tools -> think -> ... -> check -> you_decide
      ^                                     |           |
      +------ the answer is wrong ----------+           |
      +------ "look again" -----------------------------+

think       picks the next tools (an AI model, or simple rules)
use_tools   calls them on the MCP server
check       compares the answer with what the tools found
you_decide  waits for a person

PostgreSQL saves the place after every step. If the server stops, the run continues.
"""

import atexit
import copy
import json
import time
from functools import cache
from typing import Literal, TypedDict

from langgraph.checkpoint.postgres import PostgresSaver
from langgraph.graph import END, StateGraph
from langgraph.types import Command, interrupt
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool
from pydantic import ValidationError

from ..config import settings
from ..database import events, store
from ..mcp import client as mcp_client
from ..rag import rulebook
from ..tracing import recorder, story
from . import notebook
from .answer import CHECKED, Answer, problems
from .brains import BrainError, next_step


class State(TypedDict):
    run_id: str
    mode: str
    case: dict  # the tender, and what the built-in rules need to know about us
    items: list[dict]  # the conversation, in OpenAI's format
    book: dict  # the notebook: what the tools found
    turns: int
    returns: int
    result: dict | None
    question: str  # what you asked, until the agent has acted on it


def start_state(run_id: str, mode: str, tender_id: str) -> State:
    tender, company = store.tender(tender_id), store.company()
    free: dict[str, int] = {}
    for person in company["employees"]:
        free[person["role"]] = free.get(person["role"], 0) + person["available"]
    case = {
        "tender_id": tender_id,
        "document": tender["document"],
        "requirements": store.requirements(tender),
        "free_people": free,
        "partner_names": {p["id"]: p["name"] for p in company["partners"]},
        "known_certificates": store.known_certificates(),
    }
    ask = f"Should {company['profile']['name']} bid for tender {tender_id}?"
    return {
        "run_id": run_id,
        "mode": mode,
        "case": case,
        "items": [{"role": "user", "content": ask}],
        "book": notebook.new(),
        "turns": 0,
        "returns": 0,
        "result": None,
        "question": "",
    }


def _enter(state: State, node: str) -> None:
    """Tell the screen where we are. The built-in rules are very fast, so they pause for the person watching."""
    events.add(state["run_id"], "node", node=node)
    _pause(state)


def _pause(state: State) -> None:
    if state["mode"] == "offline":
        time.sleep(settings().agent_step_seconds)


def _open_calls(state: State) -> list[dict]:
    """The tool calls that have no answer yet."""
    answered = {i["call_id"] for i in state["items"] if i.get("type") == "function_call_output"}
    return [i for i in state["items"] if i.get("type") == "function_call" and i["call_id"] not in answered]


def _reply(call: dict, result: dict) -> dict:
    return {
        "type": "function_call_output",
        "call_id": call["call_id"],
        "output": json.dumps(result, ensure_ascii=False),
    }


def think(state: State) -> Command[Literal["use_tools", "check"]]:
    if state["turns"] >= settings().agent_max_turns:
        raise BrainError(f"The agent did not finish within {settings().agent_max_turns} turns, so I stopped it.")
    _enter(state, "think")
    number = events.step_number(state["run_id"])
    step = next_step(state["mode"], state["case"], state["items"], state["book"], state["question"], number)
    calls = [i for i in step["items"] if i.get("type") == "function_call"]
    events.add_usage(state["run_id"], step["usage"])
    if not calls:
        raise BrainError("The model answered without using a tool. Press Continue to try again.")
    done = len(calls) == 1 and calls[0]["name"] == "submit_answer"
    return Command(
        update={"items": state["items"] + step["items"], "turns": state["turns"] + 1, "question": ""},
        goto="check" if done else "use_tools",
    )


def use_tools(state: State) -> Command[Literal["think"]]:
    _enter(state, "use_tools")
    book, replies = copy.deepcopy(state["book"]), []
    offered = [t["name"] for t in mcp_client.tools()]
    for call in _open_calls(state):
        name, started = call["name"], time.monotonic()
        try:
            args = json.loads(call["arguments"])
        except ValueError:
            args = {}
        why = args.pop("why", "")
        events.add(state["run_id"], "tool_call", call=call["call_id"], tool=name, why=why, args=args)
        title = f"{events.step_number(state['run_id'])} · Tool · {name}"
        if about := args.get("requirement_id"):
            title += f" ({about})"
        with recorder.step(title, "tool", args, metadata={"why": why, "call_id": call["call_id"]}) as seen:
            try:
                if name == "submit_answer":
                    raise mcp_client.ToolProblem(
                        "Hand in the answer on its own, after you have read the other results."
                    )
                if name not in offered:
                    raise mcp_client.ToolProblem(f"There is no tool called {name}.")
                result, ok = (
                    notebook.write(book, name, args, mcp_client.call(name, args, state["case"]["tender_id"])),
                    True,
                )
            except mcp_client.ToolProblem as problem:
                result, ok = {"error": str(problem)}, False
                seen.update(level="WARNING", status_message=recorder.safe(str(problem)))
            seen.update(output=result)
        seconds = round(time.monotonic() - started, 2)
        _pause(state)
        events.add(
            state["run_id"], "tool_result", call=call["call_id"], tool=name, ok=ok, result=result, seconds=seconds
        )
        replies.append(_reply(call, result))
    return Command(update={"items": state["items"] + replies, "book": book}, goto="think")


def check(state: State) -> Command[Literal["think", "you_decide"]]:
    _enter(state, "check")
    call, book = _open_calls(state)[0], state["book"]
    given = json.loads(call["arguments"])
    given.pop("why", None)
    needs = store.requirements(store.tender(state["case"]["tender_id"]))
    title = f"{events.step_number(state['run_id'])} · Guardrail · attempt {state['returns'] + 1}"
    shown, rules = recorder.view(story.claims, needs, book, given), {"what_is_checked": CHECKED}
    with recorder.step(title, "guardrail", shown, metadata=rules) as seen:
        try:
            answer = Answer.model_validate(given)
            wrong = problems(needs, book, answer)
        except ValidationError as error:
            wrong = [f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in error.errors()[:5]]
        seen.update(output={"passed": not wrong, "problems": wrong})
        if wrong:
            seen.update(
                name=f"{title} · failed ({len(wrong)})", level="WARNING", status_message=recorder.safe(wrong[0])
            )
        else:
            seen.update(name=f"{title} · passed")
    if wrong:
        events.add(state["run_id"], "returned", problems=wrong)
        if state["returns"] + 1 >= settings().agent_max_returns:
            raise BrainError(
                f"The answer failed its checks {settings().agent_max_returns} times, so I did not accept it. Last problem: {wrong[0]}"
            )
        reply = _reply(call, {"accepted": False, "problems": wrong})
        return Command(update={"items": state["items"] + [reply], "returns": state["returns"] + 1}, goto="think")
    result = answer.model_dump() | {
        "needs": needs,
        "cost": book["costs"].get(answer.cost_id),
        "ways": list(book["costs"].values()) if book["compared"] else [],
        "win_chance": book["win_chance"],
        "partner": next((p for p in store.company()["partners"] if p["id"] == answer.partner_id), None),
        "quotes": [
            q.model_dump() | {k: rulebook.rules()[q.rule_id][k] for k in ("title", "title_ar", "text", "text_ar")}
            for q in answer.quotes
        ],
    }
    events.add(state["run_id"], "accepted", decision=answer.decision)
    recorder.note(
        f"{events.step_number(state['run_id'])} · Final recommendation · {answer.decision.replace('_', ' ').upper()}",
        "chain",
        recorder.view(story.evidence, result, book),
        recorder.view(story.recommendation, result),
    )
    return Command(
        update={"items": state["items"] + [_reply(call, {"accepted": True})], "result": result}, goto="you_decide"
    )


def you_decide(state: State) -> Command[Literal["think", "__end__"]]:
    """Wait here, for minutes or for weeks, until a person decides."""
    decision = interrupt(state["result"]["decision"])
    if decision["action"] != "look_again":
        return Command(goto=END)
    ask = {"role": "user", "content": f"Look into this before I decide: {decision['note']}"}
    return Command(
        update={"items": state["items"] + [ask], "question": decision["note"], "turns": 0, "returns": 0}, goto="think"
    )


@cache
def agent():
    pool = ConnectionPool(
        settings().database_url,
        min_size=1,
        max_size=8,
        open=True,
        kwargs={"autocommit": True, "prepare_threshold": 0, "row_factory": dict_row},
    )
    atexit.register(pool.close)
    saver = PostgresSaver(pool)
    saver.setup()
    build = StateGraph(State)
    for node in (think, use_tools, check, you_decide):
        build.add_node(node)
    build.set_entry_point("think")
    return build.compile(checkpointer=saver)
