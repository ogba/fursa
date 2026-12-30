"""One function for each step that we show in Langfuse.

The agent calls these functions in one line, so its own code stays about the agent.
If you want to understand the agent, you can skip this file.

    record_...   the step is already finished: record it
    open_...     the step is starting: use it with "with", so Langfuse also measures the time
"""

import json
from datetime import datetime

from ..database import event_store
from ..database.tables import Evaluation, current_time
from . import privacy, recorder, trace_content

# ---- An evaluation ------------------------------------------------------------------------


def open_part_of_evaluation(evaluation: Evaluation, tender: dict, trace_title: str, request: str):
    """A part of an evaluation: the first work, the work after a stop, or a further investigation."""
    trace_input = {
        "request": request,
        "tender": recorder.prepare(trace_content.summarize_tender, tender),
        "mode": evaluation.execution_mode,
    }
    full_title = recorder.title_with_detail(trace_title, tender["title"])
    return recorder.record_step(full_title, "agent", trace_input, evaluation_id=evaluation.id)


def record_input(evaluation_id: str, initial_state: dict, tender: dict) -> None:
    """Step 01: the question and the tender."""
    trace_title = f"{event_store.next_step_number(evaluation_id)} · Input · request and tender"
    recorder.record_finished_step(
        trace_title, "span", recorder.prepare(trace_content.describe_first_input, initial_state, tender)
    )


def record_recommendation(evaluation_id: str, final_recommendation: dict, tool_evidence: dict) -> None:
    """The accepted answer, and where every part of it comes from."""
    decision = final_recommendation["decision"].replace("_", " ").upper()
    recorder.record_finished_step(
        f"{event_store.next_step_number(evaluation_id)} · Final recommendation · {decision}",
        "chain",
        recorder.prepare(trace_content.list_sources_of_recommendation, final_recommendation, tool_evidence),
        recorder.prepare(trace_content.summarize_recommendation, final_recommendation),
    )


def record_manager_decision(evaluation: Evaluation, tender: dict, action: str, note: str) -> None:
    """What the person saw, what they chose, and how long it took."""
    # Step 1: How long did the last accepted answer wait?
    answer_accepted_at = ""
    for event in event_store.list_events(evaluation.id):
        if event["kind"] == "accepted":
            answer_accepted_at = event["at"]
    seconds_waited = (current_time() - datetime.fromisoformat(answer_accepted_at)).total_seconds()

    # Step 2: Record the decision in the trace of this evaluation

    with recorder.record_evaluation(evaluation.id, tender, evaluation.analysis_number, evaluation.execution_mode):
        decision_description = trace_content.DECISION_DESCRIPTIONS[action]
        trace_title = f"{event_store.next_step_number(evaluation.id)} · Human decision · {decision_description}"
        trace_input = {
            "the_person_saw": recorder.prepare(trace_content.summarize_recommendation, evaluation.final_recommendation)
        }
        with recorder.record_step(trace_title, "span", trace_input, evaluation_id=evaluation.id) as trace_step:
            trace_step.update(
                output={"decision": action, "note": note},
                metadata={"seconds_until_the_decision": round(seconds_waited)},
            )
        recorder.save_score(evaluation.id, "your_decision", action, note)
    recorder.send_now()


# ---- The choice of the next step ------------------------------------------------------


def title_of_openai_call(evaluation_id: str, conversation_history: list[dict]) -> str:
    """Example: "05 · AI generation", or "09 · AI correction" after the guardrails refused an answer."""
    call_kind = "generation"
    if trace_content.was_last_answer_refused(conversation_history):
        call_kind = "correction"
    return f"{event_store.next_step_number(evaluation_id)} · AI {call_kind}"


def open_openai_call(trace_title: str, request: dict):
    """One request to OpenAI: everything that we send."""
    trace_input = {"instructions": request["instructions"], "input": request["input"], "tools": request["tools"]}
    other_parameters = {}
    for parameter_name, value in request.items():
        if parameter_name not in ("instructions", "input", "tools", "model"):
            other_parameters[parameter_name] = json.dumps(value)
    return recorder.record_step(
        trace_title, "generation", trace_input, model=request["model"], model_parameters=other_parameters
    )


def add_openai_response(
    trace_step, trace_title: str, raw_response, response, new_conversation_items: list[dict]
) -> None:
    """Add what OpenAI answered. The encrypted reasoning of the model is left out: nobody can read it."""
    tool_calls = []
    visible_items = []
    for item in new_conversation_items:
        if item["type"] == "function_call":
            tool_calls.append(item)
        if item["type"] != "reasoning":
            visible_items.append(item)
    hidden_item_count = len(new_conversation_items) - len(visible_items)
    trace_step.update(
        name=f"{trace_title} → {trace_content.describe_tool_calls(tool_calls)}",
        output=visible_items,
        usage_details=count_tokens_once(response.usage),
        metadata={
            "status": response.status,
            "answered_by": response.model,
            "openai_request_id": raw_response.request_id,
            "retries_by_the_library": raw_response.retries_taken,
            "private_reasoning": f"{hidden_item_count} encrypted items, not readable and not recorded",
        },
    )


def count_tokens_once(usage) -> dict:
    """Put every token in exactly one group, so Langfuse works out the right cost.

    OpenAI counts the cached tokens inside the input, and the reasoning inside the output.
    Langfuse adds up all the groups. Without this, it would count those tokens twice.
    """
    if not usage:
        return {}
    cached_tokens = usage.input_tokens_details.cached_tokens
    cache_write_tokens = getattr(usage.input_tokens_details, "cache_write_tokens", 0) or 0
    reasoning_tokens = usage.output_tokens_details.reasoning_tokens
    return {
        "input": usage.input_tokens - cached_tokens - cache_write_tokens,
        "input_cached_tokens": cached_tokens,
        "input_cache_write_tokens": cache_write_tokens,
        "output": usage.output_tokens - reasoning_tokens,
        "output_reasoning_tokens": reasoning_tokens,
    }


def record_built_in_rules(
    evaluation_id: str, conversation_history: list[dict], investigation_request: str, tool_calls: list[dict]
) -> None:
    """The same step for the built-in rules: what they saw, and which tools they chose."""
    trace_title = f"{event_store.next_step_number(evaluation_id)} · Built-in rules"
    recorder.record_finished_step(
        f"{trace_title} → {trace_content.describe_tool_calls(tool_calls)}",
        "span",
        {"messages": conversation_history, "question": investigation_request},
        tool_calls,
        metadata={"note": "No AI model was used."},
    )


# ---- The chat about a finished evaluation -----------------------------------------------


def open_chat_question(evaluation_id: str, question_id: int, question: str):
    """One question in the chat. It has its own trace, apart from the evaluation."""
    trace_title = recorder.title_with_detail("Chat", question[:100])
    trace_key = recorder.chat_trace_key(evaluation_id, question_id)
    return recorder.record_step(trace_title, "agent", {"question": question}, evaluation_id=trace_key)


def open_chat_tool_call(tool_call_id: str, tool_name: str, reason: str, arguments: dict):
    """One tool call for a question."""
    return recorder.record_step(
        f"Tool · {tool_name}", "tool", arguments, metadata={"why": reason, "call_id": tool_call_id}
    )


# ---- Tools and guardrails -----------------------------------------------------------------


def open_tool_call(evaluation_id: str, tool_call_id: str, tool_name: str, reason: str, arguments: dict):
    """One tool call. The steps of the MCP server appear inside it."""
    trace_title = f"{event_store.next_step_number(evaluation_id)} · Tool · {tool_name}"
    if arguments.get("requirement_id"):
        trace_title += f" ({arguments['requirement_id']})"
    return recorder.record_step(trace_title, "tool", arguments, metadata={"why": reason, "call_id": tool_call_id})


def add_warning(trace_step, message: str) -> None:
    """Mark a step yellow in Langfuse, with a message."""
    trace_step.update(level="WARNING", status_message=privacy.clean_for_langfuse(data=message))


def record_guardrails(state: dict, requirements: list[dict], submitted_answer: dict, problems: list[str]) -> None:
    """One check of the answer: passed, or failed with the list of problems."""
    attempt_number = state["validation_rejection_count"] + 1
    trace_title = f"{event_store.next_step_number(state['evaluation_id'])} · Guardrail · attempt {attempt_number}"
    trace_input = recorder.prepare(
        trace_content.compare_answer_with_evidence, requirements, state["tool_evidence"], submitted_answer
    )
    metadata = {"what_is_checked": trace_content.WHAT_THE_GUARDRAILS_CHECK}

    with recorder.record_step(trace_title, "guardrail", trace_input, metadata=metadata) as trace_step:
        trace_step.update(output={"passed": not problems, "problems": problems})
        if problems:
            trace_step.update(name=f"{trace_title} · failed ({len(problems)})")
            add_warning(trace_step, problems[0])
        else:
            trace_step.update(name=f"{trace_title} · passed")


# ---- Inside the tools: money and prediction ---------------------------------------------------


def record_calculation(calculation: dict, calculation_inputs: dict) -> None:
    """One calculation, with its inputs and its formulas."""
    formulas = {
        "overhead": "overhead % of the team cost",
        "reserve": "contingency % of team cost + other costs",
        "partner_and_guarantee": "their % of the contract value",
        "margin": "(contract value - total cost) / contract value",
    }
    trace_title = recorder.title_with_detail(
        f"Finance · {calculation['delivery_name']}", f"margin {calculation['margin_pct']}%"
    )
    recorder.record_finished_step(trace_title, "span", calculation_inputs, calculation, metadata=formulas)


def record_prediction(model_input: dict, win_chance: float, score_on_unseen_bids: float, number_of_bids: int) -> None:
    """One answer of the prediction model."""
    predicted_class = "lost"
    if win_chance >= 0.5:
        predicted_class = "won"
    output = {
        "win_probability": round(win_chance, 4),
        "predicted_class": predicted_class,
        "confidence_in_that_class": round(max(win_chance, 1 - win_chance), 4),
    }
    model_details = {
        "model": "logistic regression (scikit-learn)",
        "learned_from": f"{number_of_bids} mock past bids, 75% to learn and 25% to test",
        "roc_auc_on_unseen_bids": score_on_unseen_bids,
    }
    trace_title = recorder.title_with_detail("ML prediction", f"{win_chance:.0%} chance to win")
    recorder.record_finished_step(trace_title, "span", model_input, output, metadata=model_details)
