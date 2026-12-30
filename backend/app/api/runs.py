"""Evaluations: start the agent, follow it live, decide, and look back.

The addresses and the JSON keep the short word "run", because the screens use them.

    POST /api/runs                 start the agent     -> evaluation_manager.start_evaluation()
    GET  /api/runs/{id}/events     follow it live      -> stream_events() in this file
    POST /api/runs/{id}/decide     approve or reject   -> evaluation_manager.apply_manager_decision()
    POST /api/runs/{id}/continue   go on after a stop  -> evaluation_manager.continue_evaluation()
"""

import asyncio
import json
from typing import Annotated, Literal

from fastapi import APIRouter, Header, HTTPException, Request
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel, Field

from ..agent import evaluation_manager
from ..database import evaluation_store, event_store, tender_store
from ..database.tables import Evaluation
from ..tracing import recorder

router = APIRouter()

SECONDS_BETWEEN_UPDATES = 0.25


# The JSON that the screen sends. (These are # comments: FastAPI would publish a text in quotes)
class NewEvaluationRequest(BaseModel):
    tender_id: str
    mode: Literal["live", "offline"]  # live = AI model, offline = built-in rules


class ManagerDecisionRequest(BaseModel):
    action: Literal["approve", "reject", "look_again"]
    note: str = Field(default="", max_length=1000)


# ---- Look at evaluations ------------------------------------------------------------------


@router.get("/runs")
def list_evaluations() -> list[dict]:
    """Every evaluation, the newest first, with the name and the logo of its tender."""
    tenders_by_id = {}
    for tender in tender_store.list_tenders():
        tenders_by_id[tender["id"]] = tender

    evaluations_with_tender = []
    for evaluation in list_evaluation_summaries():
        tender = tenders_by_id[evaluation["tender_id"]]
        for field in ("title", "title_ar", "agency", "agency_ar", "logo"):
            evaluation[field] = tender.get(field)
        evaluations_with_tender.append(evaluation)
    return evaluations_with_tender


@router.get("/runs/{evaluation_id}")
def get_evaluation(evaluation_id: str) -> dict:
    # The short version, and then everything else that the result page shows
    evaluation = _find_evaluation(evaluation_id)
    details = _summarize_evaluation(evaluation)
    details["previous"] = _find_previous_evaluation(evaluation)
    details["result"] = evaluation.final_recommendation
    details["usage"] = evaluation.token_usage
    details["error"] = evaluation.error_message
    details["decisions"] = evaluation.manager_decisions
    details["trace"] = recorder.trace_link(evaluation_id)
    return details


@router.get("/runs/{evaluation_id}/download")
def download_evaluation(evaluation_id: str) -> JSONResponse:
    """Everything about one evaluation in one file: the tender, the answer, the decisions and every step."""
    evaluation = get_evaluation(evaluation_id)
    download_content = {
        "note": "Our company, the rules and the past bids are mock data.",
        "tender": tender_store.get_tender(evaluation["tender_id"]),
        "run": evaluation,
        "steps": event_store.list_events(evaluation_id),
    }
    file_name = f"fursa-{evaluation['tender_id']}-run-{evaluation['number']}.json"
    return JSONResponse(download_content, headers={"Content-Disposition": f'attachment; filename="{file_name}"'})


# ---- Start, continue and decide --------------------------------------------------------


@router.post("/runs")
def start_evaluation(request_body: NewEvaluationRequest) -> dict:
    # The agent works in its own thread. So this answer comes at once, and the screen then follows the events
    evaluation_id = evaluation_manager.create_evaluation(request_body.tender_id, request_body.mode)
    evaluation_manager.start_evaluation(evaluation_id)
    return {"id": evaluation_id}


@router.post("/runs/{evaluation_id}/continue")
def continue_evaluation(evaluation_id: str) -> dict:
    # Only a stopped evaluation can go on. The others get the answer 409
    evaluation_manager.continue_evaluation(evaluation_id)
    return get_evaluation(evaluation_id)


@router.post("/runs/{evaluation_id}/decide")
def decide_on_evaluation(evaluation_id: str, request_body: ManagerDecisionRequest) -> dict:
    # "Reject" and "look again" need a reason. The agent also reads the note of "look again"
    note = request_body.note.strip()
    if request_body.action != "approve" and not note:
        raise HTTPException(422, "Please write a short note first.")
    evaluation_manager.apply_manager_decision(evaluation_id, request_body.action, note)
    return get_evaluation(evaluation_id)


# ---- Follow an evaluation live --------------------------------------------------------------------


@router.get("/runs/{evaluation_id}/events")
async def stream_events(
    evaluation_id: str, request: Request, last_event_id: Annotated[int, Header()] = 0
) -> StreamingResponse:
    """Live updates. A browser that reconnects sends the last id it saw and misses nothing.

    This is SSE (server-sent events): one long answer, and we add a line for every new event.
    """
    await asyncio.to_thread(_find_evaluation, evaluation_id)  # gives a 404 before the stream starts
    return StreamingResponse(
        _send_events(evaluation_id, request, last_event_id),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


async def _send_events(evaluation_id: str, request: Request, last_sent_event_id: int):
    """Send every new event, until the evaluation does not work any more or the browser leaves."""
    while not await request.is_disconnected():
        # Read the status before the events. The other way round, we could miss the last ones.
        # to_thread: the database call waits in another thread, so the server can help other people
        evaluation = await asyncio.to_thread(_find_evaluation, evaluation_id)
        new_events = await asyncio.to_thread(event_store.list_events, evaluation_id, last_sent_event_id)
        for event in new_events:
            last_sent_event_id = event["id"]
            yield f"id: {last_sent_event_id}\ndata: {json.dumps(event, ensure_ascii=False)}\n\n"
        if evaluation.status != "running":
            yield f"event: done\ndata: {evaluation.status}\n\n"
            return
        await asyncio.sleep(SECONDS_BETWEEN_UPDATES)


# ---- Small helpers ---------------------------------------------------------------------------


def list_evaluation_summaries() -> list[dict]:
    """The short version of every evaluation, the newest first. The tender pages use it too."""
    summaries = []
    for evaluation in evaluation_store.list_evaluations():
        summaries.append(_summarize_evaluation(evaluation))
    return summaries


def _find_evaluation(evaluation_id: str) -> Evaluation:
    """The row from the database, or the answer 404 if there is none."""
    evaluation = evaluation_store.get_evaluation(evaluation_id)
    if not evaluation:
        raise HTTPException(404, "I can't find that run.")
    return evaluation


def _summarize_evaluation(evaluation: Evaluation) -> dict:
    """The short version of an evaluation, for the lists. The names on the left are the API: the screens use them."""
    decision = None  # no decision yet: the agent still works, or it stopped
    if evaluation.final_recommendation:
        decision = evaluation.final_recommendation["decision"]
    return {
        "id": evaluation.id,
        "tender_id": evaluation.tender_id,
        "number": evaluation.analysis_number,
        "status": evaluation.status,
        "mode": evaluation.execution_mode,
        "created_at": evaluation.created_at.isoformat(),
        "seconds": evaluation.working_seconds,
        "decision": decision,
    }


def _find_previous_evaluation(evaluation: Evaluation) -> dict | None:
    """The last analysis of the same tender that had a result, so the screen can compare."""
    for other_evaluation in list_evaluation_summaries():  # the newest first, so the first match is the last one
        is_same_tender = other_evaluation["tender_id"] == evaluation.tender_id
        is_earlier = other_evaluation["number"] < evaluation.analysis_number
        has_result = other_evaluation["decision"] is not None
        if is_same_tender and is_earlier and has_result:
            return other_evaluation
    return None
