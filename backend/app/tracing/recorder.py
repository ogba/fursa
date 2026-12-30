"""Langfuse records each run, so you can follow it from the question to the person's decision.

One run is one trace. A trace has steps, and a step can have smaller steps inside:

    Evaluation · T-102 · Move the property service to the cloud
      01 · Input · request and tender
      02 · AI generation → read_tender
      03 · Tool · read_tender
           MCP · tools/call                 (the MCP server adds its own steps below this)
      ...
      14 · Guardrail · attempt 1 · passed
      15 · Final recommendation · BID WITH PARTNER
    16 · Human decision · approved

How the other files use it:

    with recorder.record_step("Tool · read_tender", "tool", arguments) as step:
        result = ...
        step.update(output=result)

We record only what really happened. What must stay out is in privacy.py.
Without Langfuse keys in .env, nothing is recorded and the app works the same.
"""

import logging
from collections.abc import Callable
from contextlib import contextmanager
from functools import cache

from langfuse import Langfuse, propagate_attributes
from opentelemetry import baggage, context, trace
from opentelemetry.propagate import extract
from opentelemetry.sdk.trace import TracerProvider

from ..config import settings
from . import privacy


@cache
def langfuse_client() -> Langfuse | None:
    """The connection to Langfuse, or None if there are no keys."""
    public_key = settings().langfuse_public_key
    secret_key = settings().langfuse_secret_key.get_secret_value()
    if not public_key or not secret_key:
        return None
    return Langfuse(
        public_key=public_key,
        secret_key=secret_key,
        base_url=settings().langfuse_base_url,
        mask=privacy.clean,  # runs on everything before it leaves the app
        flush_interval=1,  # steps appear in Langfuse while the agent still works
        tracer_provider=TracerProvider(),  # only our steps: the MCP library's own ones would repeat them
    )


def trace_id_for(run_id: str) -> str:
    """Always the same for one run, so a run that stops and continues stays one trace."""
    return Langfuse.create_trace_id(seed=run_id)


def trace_link(run_id: str) -> str | None:
    """The address of the trace, for the button on the screen."""
    if not langfuse_client():
        return None
    return f"{settings().langfuse_public_url}/project/{settings().langfuse_project}/traces/{trace_id_for(run_id)}"


# ---- Record a run and its steps ------------------------------------------------


@contextmanager
def record_run(run_id: str, tender: dict, number: int, mode: str):
    """Put labels on everything inside: the name of the trace, its tags, and "hide" for a private tender.

    The labels also travel to the MCP server, because of as_baggage=True.
    """
    if not langfuse_client():
        yield
        return

    # Step 1: Prepare the labels
    is_private = privacy.tender_is_private(tender["id"])
    labels = context.get_current()
    if is_private:
        labels = baggage.set_baggage(privacy.HIDE_LABEL, "yes")
        trace_name = f"{tender['id']} · analysis {number}"
    else:
        trace_name = f"{tender['id']} · {tender['title'][:120]} · analysis {number}"

    # Step 2: Work with the labels on. At the end, take them off again
    token = context.attach(labels)
    try:
        with propagate_attributes(
            trace_name=trace_name,
            session_id=tender["id"],  # a session shows every analysis of one tender
            tags=[tender["id"], "AI model" if mode == "live" else "built-in rules"],
            metadata={"run_id": run_id},
            as_baggage=True,
        ):
            yield
    finally:
        context.detach(token)


@contextmanager
def use_labels_from_app(call_details):
    """For the MCP server: work under the labels that the app sent with its call."""
    token = context.attach(extract(call_details or {}, context.get_current()))
    try:
        yield
    finally:
        context.detach(token)


class NothingToRecord:
    """Takes the place of a step when Langfuse is off, so the other files need no "if"."""

    def update(self, **_) -> None:
        pass


@contextmanager
def record_step(name: str, kind: str, step_input=None, run_id: str = "", **more):
    """Record one step, inside the step that is open now.

    name      what the person reads in Langfuse
    kind      the kind of step in Langfuse: agent, generation, tool, retriever, guardrail, chain or span
    run_id    only for the first step of a part: it puts the step at the top of that run's trace
    """
    is_inside_a_step = trace.get_current_span().get_span_context().is_valid
    if not langfuse_client() or not (run_id or is_inside_a_step):
        # Work outside a run, such as a health check, is not recorded
        yield NothingToRecord()
        return

    trace_context = {"trace_id": trace_id_for(run_id)} if run_id else None
    problem = None
    with langfuse_client().start_as_current_observation(
        trace_context=trace_context, name=name, as_type=kind, input=step_input, **more
    ) as step:
        try:
            yield step
        except Exception as error:  # noqa: BLE001 - it is raised again below
            problem = error
            step.update(level="ERROR", status_message=_describe_error(error))
    # We raise the error outside the "with". Inside, the library would copy its full text into the record.
    if problem:
        raise problem


def _describe_error(error: Exception) -> str:
    """Our own errors are written for people. The text of any other error could hold something private."""
    is_our_error = type(error).__module__.startswith("app.")
    if is_our_error:
        return privacy.clean_text(str(error))
    return type(error).__name__


def record_finished_step(name: str, kind: str, step_input=None, output=None, **more) -> None:
    """Record something that already happened."""
    with record_step(name, kind, step_input, **more) as step:
        step.update(output=output)


def title_with_detail(title: str, detail: str) -> str:
    """Example: "ML prediction · 63% chance to win". For a private tender, only "ML prediction"."""
    if privacy.content_is_hidden():
        return title
    return f"{title} · {privacy.remove_secrets(detail)}"


def prepare(build_content: Callable, *arguments):
    """Prepare the content of a step with a function from trace_content.py.

    A mistake here must never stop a run, so we write it in the log and go on.
    """
    if not langfuse_client():
        return None
    try:
        return build_content(*arguments)
    except Exception:
        logging.getLogger("fursa").exception("could not prepare a record")
        return {"note": "This part could not be prepared. See the log of the app."}


# ---- After a run ----------------------------------------------------------------


def save_score(run_id: str, name: str, value: str, comment: str) -> None:
    """Save the person's decision next to the run, so good and bad answers can be compared later."""
    if not langfuse_client():
        return
    langfuse_client().create_score(
        trace_id=trace_id_for(run_id),
        name=name,
        value=value,
        data_type="CATEGORICAL",
        comment=privacy.clean_text(comment) if comment else None,
    )


def send_now() -> None:
    """Send everything that still waits to be sent."""
    if langfuse_client():
        langfuse_client().flush()
