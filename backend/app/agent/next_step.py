"""Who chooses the next action: the AI model, or the built-in rules.

Both return the same thing: the tools to call next. So the graph does not care which one works.
The screen always shows it.
"""

from ..tracing import trace_steps
from . import built_in_rules
from .openai_model import ask_openai_for_next_action
from .state import AgentState


def get_next_action(state: AgentState) -> dict:
    """Returns {"new_conversation_items": [tool calls], "token_usage": {tokens}}."""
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
