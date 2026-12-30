"""Ask the AI model for the next step, with the OpenAI Responses API.

    input:   the conversation so far
    output:  the tool calls that the model chooses, and how many tokens it used

The model never runs a tool. It only answers "call check_team with these inputs". Our graph then
calls the tool through MCP, adds the result to the conversation, and asks the model again.
"""

import json
from functools import cache
from pathlib import Path

import openai

from ..config import settings
from ..tracing import recorder, trace_content
from .errors import AgentStopped
from .tool_definitions import get_tool_definitions


@cache  # one client for the whole app: it keeps the connection open
def openai_client() -> openai.OpenAI:
    return openai.OpenAI(
        api_key=settings().openai_api_key.get_secret_value(),
        base_url=settings().openai_base_url,
        timeout=settings().openai_timeout,
        max_retries=settings().openai_retries,  # the library waits longer before each retry
    )


def ask_openai(conversation: list[dict], step_number: str) -> dict:
    """Send the conversation to OpenAI, and get the next tool calls.

    Example of the result:
        {"items": [{"type": "function_call", "name": "read_tender", "call_id": "...", "arguments": "{...}"}],
         "usage": {"input": 2100, "cached": 1800, "output": 45}}
    """
    # Step 1: Put the prompt, the conversation and the tools together
    request = _create_request(conversation)
    is_correction = trace_content.last_answer_was_refused(conversation)
    title = f"{step_number} · AI {'correction' if is_correction else 'generation'}"

    with recorder.record_step(
        title,
        "generation",
        {"instructions": request["instructions"], "input": request["input"], "tools": request["tools"]},
        model=request["model"],
        model_parameters=_other_parameters(request),
    ) as step:
        # Step 2: Send it. OpenAI selects a tool and fills in its input
        raw_response = _send_request(request)
        response = raw_response.parse()
        items = [item.model_dump(mode="json", exclude_none=True) for item in response.output]

        # Step 3: Record what came back
        _record_response(step, title, raw_response, response, items)

        # Step 4: An answer that was cut off is not useful
        if response.status != "completed":
            reason = response.incomplete_details.reason if response.incomplete_details else response.status
            raise AgentStopped(f"OpenAI stopped before it finished ({reason}). Press Continue to try again.")

    usage = {
        "input": response.usage.input_tokens,
        "cached": response.usage.input_tokens_details.cached_tokens,
        "output": response.usage.output_tokens,
    }
    return {"items": items, "usage": usage}


def read_instructions() -> str:
    """The prompt. It is in instructions.md, so you can change it without touching the code."""
    text = Path(__file__).with_name("instructions.md").read_text()
    return text.replace("{max_price_rise_pct}", f"{settings().max_price_rise_pct:g}")


def _create_request(conversation: list[dict]) -> dict:
    return {
        "model": settings().openai_model,
        "instructions": read_instructions(),
        "input": conversation,
        "tools": get_tool_definitions(),
        "tool_choice": "required",  # the model must always call a tool, also to hand in the answer
        "parallel_tool_calls": True,  # it may ask for several tools at once, to save time
        "max_output_tokens": settings().openai_max_output_tokens,
        "reasoning": {"effort": settings().openai_effort},
        # OpenAI keeps no copy of the conversation. So we get the model's reasoning in encrypted form,
        # and send it back with the next request. We can't read it
        "store": False,
        "include": ["reasoning.encrypted_content"],
    }


def _send_request(request: dict):
    """One request to OpenAI. Every error becomes a sentence that tells a person what to do."""
    model = request["model"]
    try:
        # The "raw" response also says how often the library had to retry
        return openai_client().responses.with_raw_response.create(**request)
    except openai.AuthenticationError as error:
        raise AgentStopped("OpenAI did not accept the API key. Check OPENAI_API_KEY in the .env file.") from error
    except (openai.PermissionDeniedError, openai.NotFoundError) as error:
        raise AgentStopped(f"This OpenAI key can't use the model {model}. Check OPENAI_MODEL.") from error
    except openai.RateLimitError as error:
        raise AgentStopped(
            "OpenAI says the limit or credit is used up. Check your balance, then press Continue."
        ) from error
    except openai.APITimeoutError as error:
        raise AgentStopped("OpenAI took too long, even after retries. Press Continue to try again.") from error
    except openai.APIConnectionError as error:
        raise AgentStopped("I can't reach OpenAI. Check the internet, then press Continue.") from error
    except openai.APIStatusError as error:
        raise AgentStopped(f"OpenAI returned an error ({error.status_code}). Press Continue to try again.") from error


# ---- For the Langfuse record -------------------------------------------------------------


def _record_response(step, title: str, raw_response, response, items: list[dict]) -> None:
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


def _other_parameters(request: dict) -> dict:
    """The settings of a request, without the parts that Langfuse shows in their own place."""
    shown_elsewhere = ("instructions", "input", "tools", "model")
    return {name: json.dumps(value) for name, value in request.items() if name not in shown_elsewhere}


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
