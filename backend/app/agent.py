"""The agent, as a LangGraph graph.

    think -> use_tools -> think ... -> prove -> manager
                ^                       |          |
                +--- problems found ----+          |
                +--- "look into this" -------------+

PostgreSQL keeps a checkpoint after every step. If the server stops, the run
continues from the last finished step.
"""

import atexit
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

from . import events
from .brains import BrainError, next_step
from .checks import find_problems
from .config import settings
from .tools import TOOLS, SubmitRecommendation, new_ledger


class State(TypedDict):
    id: str
    mode: str
    case: dict
    items: list[dict]  # the conversation, in OpenAI's format
    ledger: dict
    turns: int
    returns: int
    result: dict | None
    note: str  # what the manager asked, until the agent has acted on it


def start_state(run_id: str, mode: str, case: dict) -> State:
    ask = f"Assess tender {case['tender']['ref']} for {case['company']['profile']['name']}."
    return {"id": run_id, "mode": mode, "case": case, "items": [{"role": "user", "content": ask}],
            "ledger": new_ledger(), "turns": 0, "returns": 0, "result": None, "note": ""}


def _calls(state: State) -> list[dict]:
    """The tool calls that have no answer yet."""
    answered = {i["call_id"] for i in state["items"] if i.get("type") == "function_call_output"}
    return [i for i in state["items"] if i.get("type") == "function_call" and i["call_id"] not in answered]


def _answer(call: dict, result: dict) -> dict:
    return {"type": "function_call_output", "call_id": call["call_id"], "output": json.dumps(result, ensure_ascii=False)}


def _readable(error: ValidationError) -> str:
    return "; ".join(f"{'.'.join(map(str, e['loc'])) or 'input'}: {e['msg']}" for e in error.errors()[:5])


def think(state: State) -> Command[Literal["use_tools", "prove"]]:
    if state["turns"] >= settings().agent_max_turns:
        raise BrainError(f"The agent did not finish within {settings().agent_max_turns} turns, so I stopped it.")
    events.add(state["id"], "thinking", turn=state["turns"] + 1)
    step = next_step(state["mode"], state["case"], state["items"], state["ledger"], state["note"])
    events.add(state["id"], "usage", **step["usage"])
    update = {"items": state["items"] + step["items"], "turns": state["turns"] + 1, "note": ""}
    calls = [i for i in step["items"] if i.get("type") == "function_call"]
    if not calls:
        raise BrainError("The model answered without using a tool. Press Continue to try again.")
    alone = len(calls) == 1 and calls[0]["name"] == "submit_recommendation"
    return Command(update=update, goto="prove" if alone else "use_tools")


def use_tools(state: State) -> Command[Literal["think"]]:
    ledger, answers = json.loads(json.dumps(state["ledger"])), []
    for call in _calls(state):
        name, started = call["name"], time.monotonic()
        try:
            if name == "submit_recommendation":
                raise ValueError("Submit on its own, after you have read the other results.")
            if name not in TOOLS:
                raise ValueError(f"There is no tool called {name}.")
            schema, tool = TOOLS[name]
            args = schema.model_validate_json(call["arguments"])
            events.add(state["id"], "tool_call", call=call["call_id"], tool=name, why=args.why, args=args.model_dump(exclude={"why"}))
            result, ok = tool(state["case"], ledger, args), True
            ledger["log"].append({"tool": name, "args": args.model_dump(), "result": result})
        except ValidationError as error:
            result, ok = {"error": _readable(error)}, False
        except ValueError as error:
            result, ok = {"error": str(error)}, False
        events.add(state["id"], "tool_result", call=call["call_id"], tool=name, ok=ok, result=result,
                   seconds=round(time.monotonic() - started, 2))
        answers.append(_answer(call, result))
    return Command(update={"items": state["items"] + answers, "ledger": ledger}, goto="think")


def prove(state: State) -> Command[Literal["think", "manager"]]:
    call = _calls(state)[0]
    try:
        recommendation = SubmitRecommendation.model_validate_json(call["arguments"])
        problems = find_problems(state["case"], state["ledger"], recommendation)
    except ValidationError as error:
        recommendation, problems = None, [_readable(error)]
    if problems:
        events.add(state["id"], "returned", problems=problems)
        if state["returns"] + 1 >= settings().agent_max_returns:
            raise BrainError(f"The recommendation failed its checks {settings().agent_max_returns} times, so I did not accept it. Last problem: {problems[0]}")
        answer = _answer(call, {"accepted": False, "problems": problems})
        return Command(update={"items": state["items"] + [answer], "returns": state["returns"] + 1}, goto="think")
    result = recommendation.model_dump(exclude={"why"})
    result |= {
        "finance": state["ledger"]["finances"].get(recommendation.finance_id), "fit": state["ledger"]["fit"],
        "checks": state["ledger"]["checks"],
        "partner": next((p for p in state["case"]["company"]["partners"] if p["id"] == recommendation.partner_id), None),
    }
    events.add(state["id"], "recommendation", result=result)
    answer = _answer(call, {"accepted": True})
    return Command(update={"items": state["items"] + [answer], "result": result}, goto="manager")


def manager(state: State) -> Command[Literal["think", "__end__"]]:
    """Wait here, for minutes or for weeks, until a person decides."""
    decision = interrupt(state["result"]["headline"])
    if decision["action"] != "investigate":
        return Command(goto=END)
    note = {"role": "user", "content": f"The manager wants you to look into this before deciding: {decision['note']}"}
    return Command(update={"items": state["items"] + [note], "note": decision["note"], "turns": 0, "returns": 0}, goto="think")


@cache
def graph():
    pool = ConnectionPool(settings().database_url, min_size=1, max_size=8, open=True,
                          kwargs={"autocommit": True, "prepare_threshold": 0, "row_factory": dict_row})
    atexit.register(pool.close)
    saver = PostgresSaver(pool)
    saver.setup()
    build = StateGraph(State)
    for node in (think, use_tools, prove, manager):
        build.add_node(node)
    build.set_entry_point("think")
    return build.compile(checkpointer=saver)
