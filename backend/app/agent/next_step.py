"""Who chooses the next step: the AI model, or the built-in rules.

Both return the same thing: the tools to call next. So the graph does not care which one works.
The screen always shows it.
"""

from ..tracing import steps
from . import built_in_rules
from .openai_model import ask_openai
from .state import AgentState


def choose_next_step(state: AgentState) -> dict:
    """Returns {"items": [tool calls], "usage": {tokens}}."""
    if state["mode"] == "live":
        return ask_openai(state["items"], state["run_id"])

    tool_calls = built_in_rules.choose_tool_calls(state["case"], state["book"], state["question"])
    steps.record_built_in_rules(state["run_id"], state["items"], state["question"], tool_calls)
    return {"items": tool_calls, "usage": {}}  # no AI model, so no tokens
