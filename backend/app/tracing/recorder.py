"""Langfuse records each run, so you can follow it from the question to the person's decision.

One run is one trace. Its steps are numbered, and the numbers go on after a stop:

    Evaluation · T-102 · Move the property service to the cloud
      01 · Input · request and tender
      02 · AI generation → read_tender
      03 · Tool · read_tender
           MCP · tools/call                 (the MCP server adds its own steps below this)
      ...
      14 · Guardrail · attempt 1 · passed
      15 · Final recommendation · BID WITH PARTNER
    16 · Human decision · approved

Three rules:
- Only what really happened is recorded. The model's hidden reasoning is encrypted, so we record that
  it exists, never what it says.
- Keys, passwords, emails and Saudi phone numbers are removed before anything is sent (see _clean).
- The words of an uploaded tender stay out, unless TRACE_CONTENT=all.

Without Langfuse keys in .env, nothing is recorded and the app works the same.
"""

import logging
import re
from contextlib import contextmanager
from functools import cache

from langfuse import Langfuse, propagate_attributes
from opentelemetry import baggage, context, trace
from opentelemetry.propagate import extract
from opentelemetry.sdk.trace import TracerProvider

from ..config import settings

HIDE = "fursa_hide"  # travels with the MCP call, so the server hides the same things

SECRETS = [
    (re.compile(r"\b(sk|pk)-[\w-]{8,}"), "[key removed]"),
    (re.compile(r"(?i)\bbearer\s+[\w.~+/-]{8,}=*"), "[key removed]"),
    (re.compile(r"(\w+://[^\s:/@]+):[^\s@/]+@"), r"\1:[password removed]@"),
    (re.compile(r"[\w.+-]+@[\w-]+(\.[\w-]+)+"), "[email removed]"),
    (re.compile(r"(?<![\w.,])(?:(?:\+|00)966[\s-]?\d(?:[\s-]?\d){7,8}|05\d(?:[\s-]?\d){7})(?!\w)"), "[phone removed]"),
]


@cache
def client() -> Langfuse | None:
    s = settings()
    if not (s.langfuse_public_key and s.langfuse_secret_key.get_secret_value()):
        return None
    return Langfuse(
        public_key=s.langfuse_public_key,
        secret_key=s.langfuse_secret_key.get_secret_value(),
        base_url=s.langfuse_base_url,
        mask=_clean,
        flush_interval=1,  # steps appear in Langfuse while the agent still works
        tracer_provider=TracerProvider(),  # only our steps: the MCP library's own ones would repeat them
    )


# ---- What must not be recorded ------------------------------------------------


def _clean(*, data, **_):
    """Langfuse calls this for every input, output and metadata, before it leaves the app."""
    return _outline(data) if baggage.get_baggage(HIDE) else _without_secrets(data)


def _without_secrets(data):
    if isinstance(data, dict):
        return {
            k: f"[encrypted by OpenAI, {len(v)} characters, not recorded]"
            if k == "encrypted_content" and isinstance(v, str)
            else _without_secrets(v)
            for k, v in data.items()
        }
    if isinstance(data, list | tuple):
        return [_without_secrets(v) for v in data]
    if isinstance(data, str):
        for pattern, instead in SECRETS:
            data = pattern.sub(instead, data)
    return data


def _outline(data):
    """The shape without the content: which fields, how many items, yes or no."""
    if isinstance(data, dict):
        return {k: _outline(v) for k, v in data.items()}
    if isinstance(data, list | tuple):
        return [_outline(v) for v in data]
    return data if data is None or isinstance(data, bool) else "[hidden]"


def hides(tender_id: str) -> bool:
    """The tenders that come with the app are mock or public. An uploaded one may be private."""
    allowed = settings().trace_content
    return allowed == "none" or (allowed == "demo" and tender_id.startswith("MY-"))


# ---- Recording ----------------------------------------------------------------


class _Nothing:
    def update(self, **_) -> None:
        """Nothing to record."""


def trace_id(run_id: str) -> str:
    """Always the same for one run, so a run that stops and continues stays one trace."""
    return Langfuse.create_trace_id(seed=run_id)


@contextmanager
def run(run_id: str, tender: dict, number: int, mode: str):
    """Everything inside belongs to the trace of this run, also what the MCP server does for it."""
    if not client():
        yield
        return
    hide = hides(tender["id"])
    token = context.attach(baggage.set_baggage(HIDE, "yes") if hide else context.get_current())
    try:
        with propagate_attributes(
            trace_name=" · ".join([tender["id"], *([] if hide else [tender["title"][:120]]), f"analysis {number}"]),
            session_id=tender["id"],  # a session shows every analysis of one tender
            tags=[tender["id"], "AI model" if mode == "live" else "built-in rules"],
            metadata={"run_id": run_id},
            as_baggage=True,
        ):
            yield
    finally:
        context.detach(token)


@contextmanager
def received(meta):
    """On the MCP server: work under the labels that the app sent with its call."""
    token = context.attach(extract(meta or {}, context.get_current()))
    try:
        yield
    finally:
        context.detach(token)


@contextmanager
def step(name: str, kind: str, given=None, run_id: str = "", **more):
    """Record one step, inside the step that is open now. run_id puts it at the top of that run's trace."""
    inside = trace.get_current_span().get_span_context().is_valid
    if not client() or not (run_id or inside):  # work outside a run, such as a health check, is not recorded
        yield _Nothing()
        return
    where = {"trace_id": trace_id(run_id)} if run_id else None
    problem = None
    with client().start_as_current_observation(
        trace_context=where, name=name, as_type=kind, input=given, **more
    ) as seen:
        try:
            yield seen
        except Exception as error:  # noqa: BLE001 - it is raised again below
            problem = error
            # Our own errors are written for people. Any other text could hold something private.
            ours = type(error).__module__.startswith("app.")
            seen.update(level="ERROR", status_message=safe(str(error)) if ours else type(error).__name__)
    if problem:  # raised here, so the library does not copy the whole error into the record
        raise problem


def note(name: str, kind: str, given=None, output=None, **more) -> None:
    """Record something that already happened."""
    with step(name, kind, given, **more) as seen:
        seen.update(output=output)


def view(build, *args):
    """Prepare something to show. A mistake here must never stop a run."""
    if not client():
        return None
    try:
        return build(*args)
    except Exception:
        logging.getLogger("fursa").exception("could not prepare a record")
        return {"note": "This part could not be prepared. See the log of the app."}


def safe(text: str) -> str:
    """For names and messages, which Langfuse does not clean itself."""
    return "[hidden]" if baggage.get_baggage(HIDE) else _without_secrets(text)


def titled(name: str, detail: str) -> str:
    """A name with a detail behind it, unless details must stay out."""
    return name if baggage.get_baggage(HIDE) else f"{name} · {_without_secrets(detail)}"


def score(run_id: str, name: str, value: str, comment: str) -> None:
    """Save the person's decision next to the run, so good and bad answers can be compared later."""
    if client():
        client().create_score(
            trace_id=trace_id(run_id),
            name=name,
            value=value,
            data_type="CATEGORICAL",
            comment=safe(comment) if comment else None,
        )


def flush() -> None:
    if client():
        client().flush()


def link(run_id: str) -> str | None:
    s = settings()
    return f"{s.langfuse_public_url}/project/{s.langfuse_project}/traces/{trace_id(run_id)}" if client() else None
