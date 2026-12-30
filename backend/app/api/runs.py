"""Runs: start the agent, follow it live, decide, and look back."""

import asyncio
import json
from typing import Annotated, Literal

from fastapi import APIRouter, Header, HTTPException, Request
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import select

from ..agent import runs
from ..database import events, store
from ..database.tables import Run, session
from ..tracing import recorder

router = APIRouter()


class NewRun(BaseModel):
    tender_id: str
    mode: Literal["live", "offline"]


class Decision(BaseModel):
    action: Literal["approve", "reject", "look_again"]
    note: str = Field(default="", max_length=1000)


def short(run: Run) -> dict:
    return {
        "id": run.id,
        "tender_id": run.tender_id,
        "number": run.number,
        "status": run.status,
        "mode": run.mode,
        "created_at": run.created_at.isoformat(),
        "seconds": run.seconds,
        "decision": (run.result or {}).get("decision"),
    }


def all_runs() -> list[dict]:
    with session() as s:
        return [short(r) for r in s.scalars(select(Run).order_by(Run.created_at.desc()))]


def find(run_id: str) -> Run:
    with session() as s:
        run = s.get(Run, run_id)
    if not run:
        raise HTTPException(404, "I can't find that run.")
    return run


@router.get("/runs")
def list_runs() -> list[dict]:
    titles = {
        t["id"]: {k: t.get(k) for k in ("title", "title_ar", "agency", "agency_ar", "logo")} for t in store.tenders()
    }
    return [r | titles[r["tender_id"]] for r in all_runs()]


@router.post("/runs")
def start(body: NewRun) -> dict:
    run_id = runs.create(body.tender_id, body.mode)
    runs.begin(run_id)
    return {"id": run_id}


@router.get("/runs/{run_id}")
def get_run(run_id: str) -> dict:
    run = find(run_id)
    before = next(
        (r for r in all_runs() if r["tender_id"] == run.tender_id and r["number"] < run.number and r["decision"]), None
    )
    return short(run) | {
        "previous": before,
        "result": run.result,
        "usage": run.usage,
        "error": run.error,
        "decisions": run.decisions,
        "trace": recorder.link(run_id),
    }


@router.get("/runs/{run_id}/events")
async def stream(run_id: str, request: Request, last_event_id: Annotated[int, Header()] = 0) -> StreamingResponse:
    """Live updates. A browser that reconnects sends the last id it saw and misses nothing."""
    await asyncio.to_thread(find, run_id)

    async def feed():
        last = last_event_id
        while not await request.is_disconnected():
            status = (await asyncio.to_thread(find, run_id)).status  # read before the events, so none are missed
            for event in await asyncio.to_thread(events.after, run_id, last):
                last = event["id"]
                yield f"id: {last}\ndata: {json.dumps(event, ensure_ascii=False)}\n\n"
            if status != "running":
                yield f"event: done\ndata: {status}\n\n"
                return
            await asyncio.sleep(0.25)

    return StreamingResponse(
        feed(), media_type="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"}
    )


@router.post("/runs/{run_id}/continue")
def resume(run_id: str) -> dict:
    runs.resume(run_id)
    return get_run(run_id)


@router.post("/runs/{run_id}/decide")
def decide(run_id: str, body: Decision) -> dict:
    if body.action != "approve" and not body.note.strip():
        raise HTTPException(422, "Please write a short note first.")
    runs.decide(run_id, body.action, body.note.strip())
    return get_run(run_id)


@router.get("/runs/{run_id}/download")
def download(run_id: str) -> JSONResponse:
    """Everything about one run in one file: the tender, the answer, the decisions and every step."""
    run = get_run(run_id)
    everything = {
        "note": "Our company, the rules and the past bids are mock data.",
        "tender": store.tender(run["tender_id"]),
        "run": run,
        "steps": events.after(run_id),
    }
    return JSONResponse(
        everything,
        headers={"Content-Disposition": f'attachment; filename="fursa-{run["tender_id"]}-run-{run["number"]}.json"'},
    )
