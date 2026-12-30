"""Langfuse records each evaluation, so you can follow it from the question to the person's decision.

One evaluation is one trace. A trace has steps, and a step can have smaller steps inside:

    Evaluation · T-102 · Move the property service to the cloud
      01 · Input · request and tender
      02 · AI generation → read_tender
      03 · Tool · read_tender
           MCP · tools/call                 (the MCP server adds its own steps below this)
      ...
      14 · Guardrail · attempt 1 · passed
      15 · Final recommendation · BID WITH PARTNER
    16 · Human decision · approved

The words of Langfuse: a "trace" is one whole evaluation, and an "observation" is one step in it.
A @contextmanager is a function for "with": the part before yield runs first, the part after it at the end.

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
        mask=privacy.clean_for_langfuse,  # runs on everything before it leaves the app
        flush_interval=1,  # steps appear in Langfuse while the agent still works
        tracer_provider=TracerProvider(),  # only our steps: the MCP library's own ones would repeat them
    )


def trace_id_for(evaluation_id: str) -> str:
    """Always the same for one evaluation, so one that stops and continues stays one trace."""
    return Langfuse.create_trace_id(seed=evaluation_id)


def trace_link(evaluation_id: str) -> str | None:
    """The address of the trace, for the button on the screen."""
    if not langfuse_client():
        return None
    return (
        f"{settings().langfuse_public_url}/project/{settings().langfuse_project}/traces/{trace_id_for(evaluation_id)}"
    )


# ---- Record an evaluation and its steps ------------------------------------------------


@contextmanager
def record_evaluation(evaluation_id: str, tender: dict, analysis_number: int, execution_mode: str):
    """Put labels on everything inside: the name of the trace, its tags, and "hide" for a private tender.

    The labels also travel to the MCP server, because of as_baggage=True.
    """
    if not langfuse_client():
        yield
        return

    if execution_mode == "live":
        mode_tag = "AI model"
    else:
        mode_tag = "built-in rules"
    # The title of a private tender must not be in the name
    trace_name = f"{tender['id']} · analysis {analysis_number}"
    if not privacy.tender_is_private(tender["id"]):
        trace_name = f"{tender['id']} · {tender['title'][:120]} · analysis {analysis_number}"
    with _use_labels(tender, trace_name, [tender["id"], mode_tag], evaluation_id):
        yield


def chat_trace_key(evaluation_id: str, question_id: int) -> str:
    """Each question in the chat has its own trace. Use this key where an evaluation uses its id."""
    return f"{evaluation_id}-chat-{question_id}"


@contextmanager
def record_chat_question(evaluation_id: str, tender: dict, question: str):
    """The labels for a question in the chat. It is not a part of the evaluation, so it gets its own trace.

    Both are in the same session (the tender), and the tag "chat" tells them apart.
    """
    if not langfuse_client():
        yield
        return
    # The question is in the name of the trace, so you can find it in the list. Not for a private tender
    trace_name = f"{tender['id']} · chat"
    if not privacy.tender_is_private(tender["id"]):
        trace_name = f"{trace_name} · {privacy.remove_secrets(question)[:100]}"
    with _use_labels(tender, trace_name, [tender["id"], "chat"], evaluation_id):
        yield


@contextmanager
def _use_labels(tender: dict, trace_name: str, tags: list[str], evaluation_id: str):
    """Put the name, the tags and the session on everything inside."""
    # Step 1: Prepare the labels
    trace_labels = context.get_current()
    if privacy.tender_is_private(tender["id"]):
        trace_labels = baggage.set_baggage(privacy.HIDE_LABEL, "yes")

    # Step 2: Work with the labels on. At the end, take them off again
    context_token = context.attach(trace_labels)
    try:
        with propagate_attributes(
            trace_name=trace_name,
            session_id=tender["id"],  # a session shows every analysis of one tender
            tags=tags,
            metadata={"run_id": evaluation_id},
            as_baggage=True,
        ):
            yield
    finally:
        context.detach(context_token)


@contextmanager
def use_labels_from_app(call_details):
    """For the MCP server: work under the labels that the app sent with its call."""
    context_token = context.attach(extract(call_details or {}, context.get_current()))
    try:
        yield
    finally:
        context.detach(context_token)


class IgnoredTraceStep:
    """Takes the place of a step when Langfuse is off, so the other files need no "if"."""

    def update(self, **_) -> None:
        """Do nothing."""


@contextmanager
def record_step(name: str, step_type: str, step_input=None, evaluation_id: str = "", **observation_details):
    """Record one step, inside the step that is open now.

    name            what the person reads in Langfuse
    step_type       the type of step in Langfuse: agent, generation, tool, retriever, guardrail, chain or span
    evaluation_id   only for the first step of a part: it puts the step at the top of that evaluation's trace
    """
    # Step 1: Work outside an evaluation, such as a health check, is not recorded
    is_inside_a_step = trace.get_current_span().get_span_context().is_valid
    belongs_to_an_evaluation = evaluation_id or is_inside_a_step
    if not langfuse_client() or not belongs_to_an_evaluation:
        yield IgnoredTraceStep()
        return

    # Step 2: Open the step. None means: inside the step that is open now
    trace_context = None
    if evaluation_id:
        trace_context = {"trace_id": trace_id_for(evaluation_id)}

    # Step 3: Let the caller work. "yield" gives them the step, and an error comes back here
    raised_error = None
    with langfuse_client().start_as_current_observation(
        trace_context=trace_context, name=name, as_type=step_type, input=step_input, **observation_details
    ) as trace_step:
        try:
            yield trace_step
        except Exception as error:  # noqa: BLE001 - it is raised again below
            raised_error = error
            trace_step.update(level="ERROR", status_message=_describe_error(error))

    # Step 4: We raise the error outside the "with". Inside, the library would copy its full text into the record.
    if raised_error:
        raise raised_error


def _describe_error(error: Exception) -> str:
    """Our own errors are written for people. The text of any other error could hold something private."""
    is_our_error = type(error).__module__.startswith("app.")
    if is_our_error:
        return privacy.clean_for_langfuse(data=str(error))
    return type(error).__name__


def record_finished_step(name: str, step_type: str, step_input=None, output=None, **observation_details) -> None:
    """Record something that already happened."""
    with record_step(name, step_type, step_input, **observation_details) as trace_step:
        trace_step.update(output=output)


def title_with_detail(title: str, detail: str) -> str:
    """Example: "ML prediction · 63% chance to win". For a private tender, only "ML prediction"."""
    if privacy.content_is_hidden():
        return title
    return f"{title} · {privacy.remove_secrets(detail)}"


def prepare(build_content: Callable, *arguments):
    """Prepare the content of a step with a function from trace_content.py.

    A mistake here must never stop an evaluation, so we write it in the log and go on.
    Example: prepare(summarize_tender, tender) calls summarize_tender(tender).
    """
    if not langfuse_client():
        return None
    try:
        return build_content(*arguments)
    except Exception:
        logging.getLogger("fursa").exception("could not prepare a record")
        return {"note": "This part could not be prepared. See the log of the app."}


# ---- After an evaluation ----------------------------------------------------------------


def save_score(evaluation_id: str, name: str, value: str, comment: str) -> None:
    """Save the person's decision next to the evaluation, so good and bad answers can be compared later."""
    if not langfuse_client():
        return
    cleaned_comment = None
    if comment:
        cleaned_comment = privacy.clean_for_langfuse(data=comment)
    langfuse_client().create_score(
        trace_id=trace_id_for(evaluation_id),
        name=name,
        value=value,
        data_type="CATEGORICAL",
        comment=cleaned_comment,
    )


def send_now() -> None:
    """Send everything that still waits to be sent."""
    if langfuse_client():
        langfuse_client().flush()
