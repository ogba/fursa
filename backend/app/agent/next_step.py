"""Who chooses the next step: the AI model, or the built-in rules.

Both return the same thing: the tools to call next. So the graph does not care which one works.
The screen always shows it.
"""

from ..tracing import recorder, trace_content
from . import built_in_rules
from .openai_model import ask_openai
from .state import AgentState


def choose_next_step(state: AgentState, step_number: str) -> dict:
    """Returns {"items": [tool calls], "usage": {tokens}}. step_number is for the Langfuse record."""
    if state["mode"] == "live":
        return ask_openai(state["items"], step_number)
    return _ask_built_in_rules(state, step_number)


def _ask_built_in_rules(state: AgentState, step_number: str) -> dict:
    title = f"{step_number} · Built-in rules"
    shown_input = {"messages": state["items"], "question": state["question"]}
    with recorder.record_step(title, "span", shown_input, metadata={"note": "No AI model was used."}) as step:
        tool_calls = built_in_rules.choose_tool_calls(state["case"], state["book"], state["question"])
        step.update(name=f"{title} → {trace_content.describe_tool_calls(tool_calls)}", output=tool_calls)
    return {"items": tool_calls, "usage": {}}  # no AI model, so no tokens
