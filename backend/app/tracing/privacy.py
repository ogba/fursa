"""What must never reach Langfuse.

Two rules:

    1. Secrets are always removed: keys, passwords, emails and Saudi phone numbers.
    2. The words of an uploaded tender are hidden, because it may be private.
       TRACE_CONTENT in the .env file can change this second rule.

How does the second rule reach every place? An evaluation can put a "hide" label on its work
(see record_evaluation in recorder.py). The label is OpenTelemetry "baggage": a small note that travels
with the work, also over the network to the MCP server.

Langfuse calls clean_for_langfuse() for everything it records, so no other file has to remember these rules.
"""

import re

from opentelemetry import baggage

from ..config import settings

HIDE_LABEL = "fursa_hide"

# Each line: what we look for, and what we write instead
SECRET_PATTERNS = [
    # OpenAI and Langfuse keys, such as sk-proj-...
    (re.compile(r"\b(sk|pk)-[\w-]{8,}"), "[key removed]"),
    # Login tokens, such as "Bearer abc..."
    (re.compile(r"(?i)\bbearer\s+[\w.~+/-]{8,}=*"), "[key removed]"),
    # The password inside an address, such as postgresql://user:password@server
    (re.compile(r"(\w+://[^\s:/@]+):[^\s@/]+@"), r"\1:[password removed]@"),
    # Emails
    (re.compile(r"[\w.+-]+@[\w-]+(\.[\w-]+)+"), "[email removed]"),
    # Saudi phone numbers, such as +966 50 123 4567 or 0501234567
    (re.compile(r"(?<![\w.,])(?:(?:\+|00)966[\s-]?\d(?:[\s-]?\d){7,8}|05\d(?:[\s-]?\d){7})(?!\w)"), "[phone removed]"),
]


def tender_is_private(tender_id: str) -> bool:
    """The tenders that come with the app are mock or public. An uploaded one (MY-1) may be private."""
    trace_content = settings().trace_content
    if trace_content == "none":
        return True
    return trace_content == "demo" and tender_id.startswith("MY-")


def content_is_hidden() -> bool:
    """Does the work that is running now have the "hide" label?"""
    return bool(baggage.get_baggage(HIDE_LABEL))


def clean_for_langfuse(*, data, **_):
    """Langfuse calls this for every input, output and metadata, before it leaves the app.

    Langfuse decides the shape of this function: the value comes as data=..., and we ignore the rest (**_).
    """
    if content_is_hidden():
        return hide_content(data)
    return remove_secrets(data)


def clean_text(text: str) -> str:
    """For names and status messages. Langfuse does not clean those itself, so we do it."""
    if content_is_hidden():
        return "[hidden]"
    return remove_secrets(text)


def remove_secrets(data):
    """Go through dictionaries and lists, and remove the secrets from every text.

    A dictionary can have more dictionaries inside. So this function calls itself for each part.

    >>> remove_secrets({"note": "write to omar@agency.gov.sa"})
    {'note': 'write to [email removed]'}
    """
    if isinstance(data, dict):
        cleaned = {}
        for key, value in data.items():
            if key == "encrypted_content" and isinstance(value, str):
                # The private reasoning of the AI model. We only say that it exists
                cleaned[key] = f"[encrypted by OpenAI, {len(value)} characters, not recorded]"
            else:
                cleaned[key] = remove_secrets(value)
        return cleaned
    if isinstance(data, list | tuple):
        return [remove_secrets(item) for item in data]
    if isinstance(data, str):
        for pattern, replacement in SECRET_PATTERNS:
            data = pattern.sub(replacement, data)
    return data


def hide_content(data):
    """Keep the shape and hide the content: which fields, how many items, yes or no.

    >>> hide_content({"title": "Secret plan", "met": True})
    {'title': '[hidden]', 'met': True}
    """
    if isinstance(data, dict):
        hidden = {}
        for key, value in data.items():
            hidden[key] = hide_content(value)
        return hidden
    if isinstance(data, list | tuple):
        return [hide_content(item) for item in data]
    if data is None or isinstance(data, bool):
        return data
    return "[hidden]"
