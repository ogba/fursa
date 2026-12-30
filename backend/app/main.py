"""The web server: the API for the screens, and the screens themselves."""

import asyncio
import json
import logging
from contextlib import asynccontextmanager
from typing import Annotated, Literal
from urllib.parse import quote

from fastapi import FastAPI, Header, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from sqlalchemy import select, text

from . import brains, events, mcp_client, predict, rag, runs, setup, store, tracing
from .config import settings
from .db import Run, session

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")


@asynccontextmanager
async def lifespan(_: FastAPI):
    setup.main()
    runs.mark_stopped()
    yield


app = FastAPI(title="Fursa", lifespan=lifespan)


@app.exception_handler(mcp_client.ServerDown)
def tools_are_down(_: Request, error: mcp_client.ServerDown) -> JSONResponse:
    return JSONResponse({"detail": str(error)}, 503)


# ---- Tenders ------------------------------------------------------------------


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


@app.get("/api/tenders")
def list_tenders() -> list[dict]:
    found = all_runs()
    return [
        {k: v for k, v in t.items() if k != "document"} | {"runs": [r for r in found if r["tender_id"] == t["id"]]}
        for t in store.tenders()
    ]


@app.get("/api/tenders/{tender_id}")
def get_tender(tender_id: str) -> dict:
    try:
        tender = store.tender(tender_id)
    except ValueError as error:
        raise HTTPException(404, "I can't find that tender.") from error
    return tender | {
        "requirements": store.requirements(tender),
        "runs": [r for r in all_runs() if r["tender_id"] == tender_id],
    }


@app.post("/api/tenders")
def add_tender(file: UploadFile) -> dict:
    """Analyse your own document instead of one from the list."""
    if (file.size or 0) > settings().max_file_mb * 1_000_000:
        raise HTTPException(413, "This file is too big.")
    try:
        reader = brains.read_card if settings().live_ready else None
        return {"id": store.add_tender((file.filename or "")[-120:], file.file.read(), reader)}
    except ValueError as error:
        raise HTTPException(422, str(error)) from error


@app.get("/api/example-files")
def example_files() -> list[str]:
    """Real tenders that people can download and then upload."""
    return sorted(p.name for p in settings().try_dir.glob("*.pdf"))


@app.get("/api/example-files/{name}")
def example_file(name: str) -> FileResponse:
    if name not in example_files():
        raise HTTPException(404, "I can't find that file.")
    return FileResponse(settings().try_dir / name, filename=name)


@app.get("/api/tenders/{tender_id}/logo")
def get_logo(tender_id: str) -> Response:
    picture = store.logo(tender_id)
    if not picture:
        raise HTTPException(404, "This tender has no logo.")
    return Response(picture, media_type="image/png")


@app.get("/api/tenders/{tender_id}/file")
def get_file(tender_id: str, download: bool = False) -> Response:
    """The original file, to show it in the page or to download it."""
    try:
        file = store.file(tender_id)
    except ValueError as error:
        raise HTTPException(404, "I can't find that tender.") from error
    kind = "application/pdf" if file.name.lower().endswith(".pdf") else "text/plain; charset=utf-8"
    how = "attachment" if download else "inline"
    return Response(
        file.content,
        media_type=kind,
        headers={
            "X-Content-Type-Options": "nosniff",
            "Content-Disposition": f"{how}; filename*=UTF-8''{quote(file.name)}",
        },
    )


# ---- Runs ---------------------------------------------------------------------


class NewRun(BaseModel):
    tender_id: str
    mode: Literal["live", "offline"]


class Decision(BaseModel):
    action: Literal["approve", "reject", "look_again"]
    note: str = Field(default="", max_length=1000)


def find(run_id: str) -> Run:
    with session() as s:
        run = s.get(Run, run_id)
    if not run:
        raise HTTPException(404, "I can't find that run.")
    return run


@app.get("/api/runs")
def list_runs() -> list[dict]:
    titles = {
        t["id"]: {k: t.get(k) for k in ("title", "title_ar", "agency", "agency_ar", "logo")} for t in store.tenders()
    }
    return [r | titles[r["tender_id"]] for r in all_runs()]


@app.post("/api/runs")
def start(body: NewRun) -> dict:
    run_id = runs.create(body.tender_id, body.mode)
    runs.begin(run_id)
    return {"id": run_id}


@app.get("/api/runs/{run_id}")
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
        "trace": tracing.link(run_id),
    }


@app.get("/api/runs/{run_id}/events")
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


@app.post("/api/runs/{run_id}/continue")
def resume(run_id: str) -> dict:
    runs.resume(run_id)
    return get_run(run_id)


@app.post("/api/runs/{run_id}/decide")
def decide(run_id: str, body: Decision) -> dict:
    if body.action != "approve" and not body.note.strip():
        raise HTTPException(422, "Please write a short note first.")
    runs.decide(run_id, body.action, body.note.strip())
    return get_run(run_id)


@app.get("/api/runs/{run_id}/download")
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


# ---- Our company ----------------------------------------------------------------


class Available(BaseModel):
    available: bool


@app.get("/api/company")
def get_company() -> dict:
    return store.company()


class MoneyRules(BaseModel):
    """All in percent. The limits keep partner + guarantee + margin below 100% of the price."""

    overhead_pct: float = Field(ge=0, le=100)
    contingency_pct: float = Field(ge=0, le=50)
    guarantee_pct: float = Field(ge=0, le=10)
    min_margin_pct: float = Field(ge=0, le=45)
    target_margin_pct: float = Field(ge=0, le=45)


@app.put("/api/company/finance")
def set_money_rules(body: MoneyRules) -> dict:
    try:
        return store.set_money_rules(body.model_dump())
    except ValueError as error:
        raise HTTPException(422, str(error)) from error


@app.put("/api/company/{kind}/{record_id}")
def set_available(kind: Literal["employees", "partners"], record_id: str, body: Available) -> dict:
    try:
        return store.set_available(kind, record_id, body.available)
    except ValueError as error:
        raise HTTPException(404, str(error)) from error


@app.post("/api/reset")
def reset() -> dict:
    try:
        setup.reset()
    except RuntimeError as error:
        raise HTTPException(409, str(error)) from error
    return {"ok": True}


# ---- How it works -------------------------------------------------------------


@app.get("/api/settings")
def public_settings() -> dict:
    s = settings()
    return {
        "live_ready": s.live_ready,
        "model": s.openai_model,
        "langfuse": s.langfuse_public_url if tracing.client() else None,
    }


@app.get("/api/tools")
def list_tools() -> list[dict]:
    """Asked from the MCP server itself, so this list is always true."""
    return [{"name": t["name"], "description": t["description"]} for t in mcp_client.tools()]


@app.get("/api/health")
def health() -> JSONResponse:
    def works(check) -> str:
        try:
            return "ok" if check() else "not ready"
        except Exception as error:  # noqa: BLE001 - a health check reports every kind of failure
            return f"problem: {type(error).__name__}"

    def database() -> bool:
        with session() as s:
            return s.execute(text("select 1")).scalar() == 1

    parts = {
        "database": works(database),
        "rule search": works(rag.ready),
        "MCP server": works(mcp_client.tools),
        "prediction model": works(predict.model),
    }
    ready = all(v == "ok" for v in parts.values())
    parts |= {
        "OpenAI": "key set" if settings().live_ready else "no key",
        "Langfuse": works(tracing.client().auth_check) if tracing.client() else "off",
    }
    return JSONResponse(parts, 200 if ready else 503)


if settings().frontend_dir.exists():
    app.mount("/", StaticFiles(directory=settings().frontend_dir, html=True), name="screens")
