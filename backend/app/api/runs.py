"""Runs: start the agent, follow it live, decide, and look back."""

import asyncio
import json
from typing import Annotated, Literal

from fastapi import APIRouter, Header, HTTPException, Request
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel, Field

from ..agent import run_manager
from ..database import event_store, run_store, tender_store
from ..database.tables import Run
from ..tracing import recorder

router = APIRouter()

SECONDS_BETWEEN_UPDATES = 0.25


class NewRun(BaseModel):
    tender_id: str
    mode: Literal["live", "offline"]


class Decision(BaseModel):
    action: Literal["approve", "reject", "look_again"]
    note: str = Field(default="", max_length=1000)


# ---- Look at runs ------------------------------------------------------------------


@router.get("/runs")
def list_runs() -> list[dict]:
    """Every run, the newest first, with the name and the logo of its tender."""
    tenders = {tender["id"]: tender for tender in tender_store.list_tenders()}
    rows = []
    for row in run_summaries():
        tender = tenders[row["tender_id"]]
        for field in ("title", "title_ar", "agency", "agency_ar", "logo"):
            row[field] = tender.get(field)
        rows.append(row)
    return rows


@router.get("/runs/{run_id}")
def get_run(run_id: str) -> dict:
    run = _find_run(run_id)
    return _summary(run) | {
        "previous": _previous_run(run),
        "result": run.result,
        "usage": run.usage,
        "error": run.error,
        "decisions": run.decisions,
        "trace": recorder.trace_link(run_id),
    }


@router.get("/runs/{run_id}/download")
def download(run_id: str) -> JSONResponse:
    """Everything about one run in one file: the tender, the answer, the decisions and every step."""
    run = get_run(run_id)
    everything = {
        "note": "Our company, the rules and the past bids are mock data.",
        "tender": tender_store.get_tender(run["tender_id"]),
        "run": run,
        "steps": event_store.list_events(run_id),
    }
    file_name = f"fursa-{run['tender_id']}-run-{run['number']}.json"
    return JSONResponse(everything, headers={"Content-Disposition": f'attachment; filename="{file_name}"'})


# ---- Start, continue and decide --------------------------------------------------------


@router.post("/runs")
def start(body: NewRun) -> dict:
    run_id = run_manager.create_run(body.tender_id, body.mode)
    run_manager.begin_run(run_id)
    return {"id": run_id}


@router.post("/runs/{run_id}/continue")
def resume(run_id: str) -> dict:
    run_manager.continue_run(run_id)
    return get_run(run_id)


@router.post("/runs/{run_id}/decide")
def decide(run_id: str, body: Decision) -> dict:
    note = body.note.strip()
    if body.action != "approve" and not note:
        raise HTTPException(422, "Please write a short note first.")
    run_manager.decide(run_id, body.action, note)
    return get_run(run_id)


# ---- Follow a run live --------------------------------------------------------------------


@router.get("/runs/{run_id}/events")
async def stream(run_id: str, request: Request, last_event_id: Annotated[int, Header()] = 0) -> StreamingResponse:
    """Live updates. A browser that reconnects sends the last id it saw and misses nothing.

    This is SSE (server-sent events): one long answer, and we add a line for every new event.
    """
    await asyncio.to_thread(_find_run, run_id)  # gives a 404 before the stream starts
    return StreamingResponse(
        _send_events(run_id, request, last_event_id),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


async def _send_events(run_id: str, request: Request, last_id: int):
    """Send every new event, until the run does not work any more or the browser leaves."""
    while not await request.is_disconnected():
        # Read the status before the events. The other way round, we could miss the last ones.
        # to_thread: the database call waits in another thread, so the server can help other people
        run = await asyncio.to_thread(_find_run, run_id)
        new_events = await asyncio.to_thread(event_store.list_events, run_id, last_id)
        for event in new_events:
            last_id = event["id"]
            yield f"id: {last_id}\ndata: {json.dumps(event, ensure_ascii=False)}\n\n"
        if run.status != "running":
            yield f"event: done\ndata: {run.status}\n\n"
            return
        await asyncio.sleep(SECONDS_BETWEEN_UPDATES)


# ---- Small helpers ---------------------------------------------------------------------------


def run_summaries() -> list[dict]:
    """The short version of every run, the newest first."""
    return [_summary(run) for run in run_store.list_runs()]


def _find_run(run_id: str) -> Run:
    run = run_store.get_run(run_id)
    if not run:
        raise HTTPException(404, "I can't find that run.")
    return run


def _summary(run: Run) -> dict:
    """The short version of a run, for the lists."""
    decision = run.result["decision"] if run.result else None
    return {
        "id": run.id,
        "tender_id": run.tender_id,
        "number": run.number,
        "status": run.status,
        "mode": run.mode,
        "created_at": run.created_at.isoformat(),
        "seconds": run.seconds,
        "decision": decision,
    }


def _previous_run(run: Run) -> dict | None:
    """The last analysis of the same tender that had a result, so the screen can compare."""
    for other in run_summaries():
        is_earlier = other["tender_id"] == run.tender_id and other["number"] < run.number
        if is_earlier and other["decision"]:
            return other
    return None
