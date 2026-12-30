"""Langfuse records each run: every step, every tool call, how long it took and what it cost.

Without Langfuse keys in .env, nothing is recorded and the app works the same.
"""

from contextlib import contextmanager
from functools import cache

from langfuse import Langfuse

from ..config import settings


@cache
def client() -> Langfuse | None:
    s = settings()
    if not (s.langfuse_public_key and s.langfuse_secret_key.get_secret_value()):
        return None
    return Langfuse(
        public_key=s.langfuse_public_key,
        secret_key=s.langfuse_secret_key.get_secret_value(),
        base_url=s.langfuse_base_url,
    )


def trace_id(run_id: str) -> str:
    return Langfuse.create_trace_id(seed=run_id)


class _Nothing:
    def update(self, **_) -> None:
        """Langfuse is off."""


@contextmanager
def step(name: str, kind: str, given=None, run_id: str = "", **more):
    """Record one step. A step inside another step is shown inside it. run_id starts the record of a run."""
    if not client():
        yield _Nothing()
        return
    where = {"trace_id": trace_id(run_id)} if run_id else None
    with client().start_as_current_observation(
        trace_context=where, name=name, as_type=kind, input=given, **more
    ) as seen:
        yield seen


def score(run_id: str, name: str, value: str, comment: str) -> None:
    """Save the person's decision next to the run, so good and bad answers can be compared later."""
    if client():
        client().create_score(
            trace_id=trace_id(run_id), name=name, value=value, data_type="CATEGORICAL", comment=comment or None
        )
        client().flush()


def flush() -> None:
    if client():
        client().flush()


def link(run_id: str) -> str | None:
    s = settings()
    return f"{s.langfuse_public_url}/project/{s.langfuse_project}/traces/{trace_id(run_id)}" if client() else None
