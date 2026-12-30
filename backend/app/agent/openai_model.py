"""Ask the AI model for the next step, with the OpenAI Responses API.

    input:   the conversation so far
    output:  the tool calls that the model chooses, and how many tokens it used

The model never runs a tool. It only answers "call check_team with these inputs". Our graph then
calls the tool through MCP, adds the result to the conversation, and asks the model again.
"""

from functools import cache
from pathlib import Path

import openai

from ..config import settings
from ..tracing import steps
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


def ask_openai(conversation: list[dict], run_id: str) -> dict:
    """Send the conversation to OpenAI, and get the next tool calls.

    Example of the result:
        {"items": [{"type": "function_call", "name": "read_tender", "call_id": "...", "arguments": "{...}"}],
         "usage": {"input": 2100, "cached": 1800, "output": 45}}
    """
    # Step 1: Put the prompt, the conversation and the tools together
    request = _create_request(conversation)
    title = steps.title_of_openai_call(run_id, conversation)
    with steps.open_openai_call(title, request) as step:
        # Step 2: Send it. OpenAI selects a tool and fills in its input
        raw_response = _send_request(request)
        response = raw_response.parse()
        items = [item.model_dump(mode="json", exclude_none=True) for item in response.output]

        # Step 3: Show the response in Langfuse
        steps.add_openai_response(step, title, raw_response, response, items)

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
