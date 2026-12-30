"""Who decides the next step: an OpenAI model, or simple written rules.

Both get the same information and return the same thing: the tools to call next.
The app always shows which one is working.
"""

import time
from functools import cache

import openai

from . import offline
from .config import settings
from .tools import specs


class BrainError(Exception):
    """Something went wrong that a person can understand and act on."""


@cache
def client() -> openai.OpenAI:
    return openai.OpenAI(
        api_key=settings().openai_api_key.get_secret_value(),
        base_url=settings().openai_base_url,
        timeout=settings().openai_timeout,
        max_retries=settings().openai_retries,  # the library waits longer before each retry
    )


def instructions() -> str:
    text = (settings().data_dir / "instructions.md").read_text()
    return text.replace("{max_price_rise_pct}", f"{settings().max_price_rise_pct:g}")


def ask_openai(items: list[dict]) -> dict:
    started = time.monotonic()
    response = _call(items)
    if response.status != "completed":
        reason = response.incomplete_details.reason if response.incomplete_details else response.status
        raise BrainError(f"OpenAI stopped before it finished ({reason}). Press Continue to try again.")
    usage = response.usage
    return {
        "items": [item.model_dump(mode="json", exclude_none=True) for item in response.output],
        "usage": {
            "calls": 1,
            "seconds": round(time.monotonic() - started, 2),
            "input": usage.input_tokens,
            "cached": usage.input_tokens_details.cached_tokens,
            "output": usage.output_tokens,
        },
    }


def _call(items: list[dict]):
    """One request to OpenAI. Every error becomes a sentence a person can use."""
    model = settings().openai_model
    try:
        return client().responses.create(
            model=model,
            instructions=instructions(),
            input=items,
            tools=specs(),
            tool_choice="required",
            parallel_tool_calls=True,
            max_output_tokens=settings().openai_max_output_tokens,
            reasoning={"effort": settings().openai_effort},
            store=False,  # OpenAI keeps no copy, so we send the encrypted reasoning back ourselves
            include=["reasoning.encrypted_content"],
        )
    except openai.AuthenticationError as error:
        raise BrainError("OpenAI did not accept the API key. Check OPENAI_API_KEY in the .env file.") from error
    except (openai.PermissionDeniedError, openai.NotFoundError) as error:
        raise BrainError(f"This OpenAI key can't use the model {model}. Check OPENAI_MODEL.") from error
    except openai.RateLimitError as error:
        raise BrainError("OpenAI says the limit or credit is used up. Check your balance, then press Continue.") from error
    except openai.APITimeoutError as error:
        raise BrainError("OpenAI took too long, even after retries. Press Continue to try again.") from error
    except openai.APIConnectionError as error:
        raise BrainError("I can't reach OpenAI. Check the internet, then press Continue.") from error
    except openai.APIStatusError as error:
        raise BrainError(f"OpenAI returned an error ({error.status_code}). Press Continue to try again.") from error


def next_step(mode: str, case: dict, items: list[dict], ledger: dict, note: str) -> dict:
    if mode == "live":
        return ask_openai(items)
    return offline.next_step(case, ledger["log"], note)
