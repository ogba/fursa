"""One function for each step that we show in Langfuse.

The agent calls these functions in one line, so its own code stays about the agent.
If you want to understand the agent, you can skip this file.

    record_...   the step is already finished: record it
    open_...     the step is starting: use it with "with", so Langfuse also measures the time
"""

import json
from datetime import datetime

from ..database import event_store
from ..database.tables import Run, current_time
from . import privacy, recorder, trace_content

# ---- A run ------------------------------------------------------------------------


def open_part_of_run(run: Run, tender: dict, title: str, request: str):
    """A part of a run: the evaluation, the work after a stop, or a further investigation."""
    shown_input = {
        "request": request,
        "tender": recorder.prepare(trace_content.tender_card, tender),
        "mode": run.mode,
    }
    full_title = recorder.title_with_detail(title, tender["title"])
    return recorder.record_step(full_title, "agent", shown_input, run_id=run.id)


def record_input(run_id: str, start_state: dict, tender: dict) -> None:
    title = f"{event_store.next_step_number(run_id)} · Input · request and tender"
    recorder.record_finished_step(title, "span", recorder.prepare(trace_content.run_input, start_state, tender))


def record_recommendation(run_id: str, result: dict, notebook: dict) -> None:
    decision = result["decision"].replace("_", " ").upper()
    recorder.record_finished_step(
        f"{event_store.next_step_number(run_id)} · Final recommendation · {decision}",
        "chain",
        recorder.prepare(trace_content.sources_of_recommendation, result, notebook),
        recorder.prepare(trace_content.recommendation, result),
    )


def record_decision(run: Run, tender: dict, action: str, note: str) -> None:
    """What the person saw, what they chose, and how long it took."""
    answer_times = [event["at"] for event in event_store.list_events(run.id) if event["kind"] == "accepted"]
    seconds_waited = (current_time() - datetime.fromisoformat(answer_times[-1])).total_seconds()

    with recorder.record_run(run.id, tender, run.number, run.mode):
        title = f"{event_store.next_step_number(run.id)} · Human decision · {trace_content.DECISION_NAMES[action]}"
        shown_input = {"the_person_saw": recorder.prepare(trace_content.recommendation, run.result)}
        with recorder.record_step(title, "span", shown_input, run_id=run.id) as step:
            step.update(
                output={"decision": action, "note": note},
                metadata={"seconds_until_the_decision": round(seconds_waited)},
            )
        recorder.save_score(run.id, "your_decision", action, note)
    recorder.send_now()


# ---- The choice of the next step ------------------------------------------------------


def title_of_openai_call(run_id: str, conversation: list[dict]) -> str:
    """Example: "05 · AI generation", or "09 · AI correction" after the guardrails refused an answer."""
    kind = "correction" if trace_content.last_answer_was_refused(conversation) else "generation"
    return f"{event_store.next_step_number(run_id)} · AI {kind}"


def open_openai_call(title: str, request: dict):
    shown_input = {"instructions": request["instructions"], "input": request["input"], "tools": request["tools"]}
    other_parameters = {}
    for name, value in request.items():
        if name not in ("instructions", "input", "tools", "model"):
            other_parameters[name] = json.dumps(value)
    return recorder.record_step(
        title, "generation", shown_input, model=request["model"], model_parameters=other_parameters
    )


def add_openai_response(step, title: str, raw_response, response, items: list[dict]) -> None:
    tool_calls = [item for item in items if item["type"] == "function_call"]
    visible_items = [item for item in items if item["type"] != "reasoning"]
    hidden_count = len(items) - len(visible_items)
    step.update(
        name=f"{title} → {trace_content.describe_tool_calls(tool_calls)}",
        output=visible_items,
        usage_details=count_tokens_once(response.usage),
        metadata={
            "status": response.status,
            "answered_by": response.model,
            "openai_request_id": raw_response.request_id,
            "retries_by_the_library": raw_response.retries_taken,
            "private_reasoning": f"{hidden_count} encrypted items, not readable and not recorded",
        },
    )


def count_tokens_once(usage) -> dict:
    """Put every token in exactly one group, so Langfuse works out the right cost.

    OpenAI counts the cached tokens inside the input, and the reasoning inside the output.
    Langfuse adds up all the groups. Without this, it would count those tokens twice.
    """
    if not usage:
        return {}
    cached = usage.input_tokens_details.cached_tokens
    written_to_cache = getattr(usage.input_tokens_details, "cache_write_tokens", 0) or 0
    reasoning = usage.output_tokens_details.reasoning_tokens
    return {
        "input": usage.input_tokens - cached - written_to_cache,
        "input_cached_tokens": cached,
        "input_cache_write_tokens": written_to_cache,
        "output": usage.output_tokens - reasoning,
        "output_reasoning_tokens": reasoning,
    }


def record_built_in_rules(run_id: str, conversation: list[dict], question: str, tool_calls: list[dict]) -> None:
    title = f"{event_store.next_step_number(run_id)} · Built-in rules"
    recorder.record_finished_step(
        f"{title} → {trace_content.describe_tool_calls(tool_calls)}",
        "span",
        {"messages": conversation, "question": question},
        tool_calls,
        metadata={"note": "No AI model was used."},
    )


# ---- Tools and guardrails -----------------------------------------------------------------


def open_tool_call(run_id: str, call_id: str, tool: str, why: str, arguments: dict):
    title = f"{event_store.next_step_number(run_id)} · Tool · {tool}"
    if arguments.get("requirement_id"):
        title += f" ({arguments['requirement_id']})"
    return recorder.record_step(title, "tool", arguments, metadata={"why": why, "call_id": call_id})


def add_warning(step, message: str) -> None:
    step.update(level="WARNING", status_message=privacy.clean_text(message))


def record_guardrails(state: dict, requirements: list[dict], submitted: dict, problems: list[str]) -> None:
    attempt = state["returns"] + 1
    title = f"{event_store.next_step_number(state['run_id'])} · Guardrail · attempt {attempt}"
    shown_input = recorder.prepare(trace_content.answer_and_evidence, requirements, state["book"], submitted)
    metadata = {"what_is_checked": trace_content.WHAT_THE_GUARDRAILS_CHECK}

    with recorder.record_step(title, "guardrail", shown_input, metadata=metadata) as step:
        step.update(output={"passed": not problems, "problems": problems})
        if problems:
            step.update(name=f"{title} · failed ({len(problems)})")
            add_warning(step, problems[0])
        else:
            step.update(name=f"{title} · passed")


# ---- Inside the tools: money and prediction ---------------------------------------------------


def record_calculation(calculation: dict, assumptions: dict) -> None:
    formulas = {
        "overhead": "overhead % of the team cost",
        "reserve": "contingency % of team cost + other costs",
        "partner_and_guarantee": "their % of the contract value",
        "margin": "(contract value - total cost) / contract value",
    }
    title = recorder.title_with_detail(
        f"Finance · {calculation['delivery_name']}", f"margin {calculation['margin_pct']}%"
    )
    recorder.record_finished_step(title, "span", assumptions, calculation, metadata=formulas)


def record_prediction(facts: dict, chance: float, score: float, number_of_bids: int) -> None:
    output = {
        "win_probability": round(chance, 4),
        "predicted_class": "won" if chance >= 0.5 else "lost",
        "confidence_in_that_class": round(max(chance, 1 - chance), 4),
    }
    about_the_model = {
        "model": "logistic regression (scikit-learn)",
        "learned_from": f"{number_of_bids} mock past bids, 75% to learn and 25% to test",
        "roc_auc_on_unseen_bids": score,
    }
    title = recorder.title_with_detail("ML prediction", f"{chance:.0%} chance to win")
    recorder.record_finished_step(title, "span", facts, output, metadata=about_the_model)
