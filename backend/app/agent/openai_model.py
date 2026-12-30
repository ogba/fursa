"""Ask the AI model for the next step, with the OpenAI Responses API.

The model never runs a tool. It only answers "call check_team with these inputs". Our graph then
calls the tool through MCP, adds the result to the conversation, and asks the model again.
get_next_action() in graph.py uses this file.
"""

from functools import cache
from pathlib import Path

import openai

from ..config import settings
from ..tracing import trace_steps
from .errors import AgentStopped
from .tool_definitions import get_chat_tool_definitions, get_tool_definitions


@cache  # one client for the whole app: it keeps the connection open
def get_openai_client() -> openai.OpenAI:
    """The connection to OpenAI. card_reader.py uses it too."""
    return openai.OpenAI(
        api_key=settings().openai_api_key.get_secret_value(),
        base_url=settings().openai_base_url,
        timeout=settings().openai_timeout,
        max_retries=settings().openai_retries,  # the library waits longer before each retry
    )


def ask_openai_for_next_action(conversation_history: list[dict], evaluation_id: str) -> dict:
    """Send the conversation to OpenAI, and get the next tool calls.

    Example of the result:
        {"new_conversation_items": [{"type": "function_call", "name": "read_tender", "call_id": "...", "arguments": "{...}"}],
         "token_usage": {"input": 2100, "cached": 1800, "output": 45}}
    """
    request = _create_request(conversation_history)
    return _ask_openai(request, trace_steps.title_of_openai_call(evaluation_id, conversation_history))


def ask_openai_in_chat(conversation: list[dict], may_use_tools: bool) -> dict:
    """The same for a question in the chat (chat.py). Here the model may also answer in words, without a tool."""
    request = _create_request(conversation) | {
        "instructions": Path(__file__).with_name("chat_instructions.md").read_text(),
        "tools": get_chat_tool_definitions(),
        "tool_choice": "auto" if may_use_tools else "none",
    }
    return _ask_openai(request, "AI generation")


def _ask_openai(request: dict, trace_title: str) -> dict:
    """Send one request, record it in Langfuse, and return the new conversation items and the tokens."""
    with trace_steps.open_openai_call(trace_title, request) as trace_step:
        # Step 1: Send it. OpenAI selects a tool and fills in its input
        raw_response = _send_request(request)
        response = raw_response.parse()
        new_conversation_items = []
        for item in response.output:
            # model_dump() turns an object of the library into a dictionary, so we can save it in the state
            new_conversation_items.append(item.model_dump(mode="json", exclude_none=True))

        # Step 2: Show the response in Langfuse
        trace_steps.add_openai_response(trace_step, trace_title, raw_response, response, new_conversation_items)

        # Step 3: An answer that was cut off is not useful
        if response.status != "completed":
            incomplete_reason = response.status
            if response.incomplete_details:
                incomplete_reason = response.incomplete_details.reason
            raise AgentStopped(f"OpenAI stopped before it finished ({incomplete_reason}). Press Continue to try again.")

    # Step 4: Count the tokens. The screen shows the total
    token_usage = {
        "input": response.usage.input_tokens,
        "cached": response.usage.input_tokens_details.cached_tokens,
        "output": response.usage.output_tokens,
    }
    return {"new_conversation_items": new_conversation_items, "token_usage": token_usage}


def read_instructions() -> str:
    """The prompt. It is in instructions.md, so you can change it without touching the code."""
    instructions = Path(__file__).with_name("instructions.md").read_text()
    return instructions.replace("{max_price_rise_pct}", f"{settings().max_price_rise_pct:g}")


def _create_request(conversation_history: list[dict]) -> dict:
    """Everything that OpenAI gets. It keeps no memory, so we send the whole conversation every time."""
    return {
        "model": settings().openai_model,
        "instructions": read_instructions(),
        "input": conversation_history,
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
    model_name = request["model"]
    try:
        # The "raw" response also says how often the library had to retry
        return get_openai_client().responses.with_raw_response.create(**request)
    except openai.AuthenticationError as error:
        raise AgentStopped("OpenAI did not accept the API key. Check OPENAI_API_KEY in the .env file.") from error
    except (openai.PermissionDeniedError, openai.NotFoundError) as error:
        raise AgentStopped(f"This OpenAI key can't use the model {model_name}. Check OPENAI_MODEL.") from error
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
