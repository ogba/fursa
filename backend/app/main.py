"""The web server: the API for the screens, and the screens themselves."""

import asyncio
import io
import json
import logging
import threading
from contextlib import asynccontextmanager
from typing import Annotated, Literal

import openai
from fastapi import Depends, FastAPI, Header, HTTPException, Request, UploadFile
from fastapi.responses import HTMLResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, ValidationError
from pypdf import PdfReader
from pypdf.errors import PdfReadError
from sqlalchemy import delete, func, or_, select, text

from . import brains, cases, company, events, ml, numbers, rag, report, runs, setup
from .config import settings
from .db import Assessment, CompanyRecord, Recording, Tender, TenderDocument, session

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
MAX_UPLOAD = 5_000_000


@asynccontextmanager
async def lifespan(_: FastAPI):
    cut_off = runs.mark_interrupted()
    if cut_off:
        logging.getLogger("fursa").warning("%s assessments were cut off by a restart", cut_off)
    threading.Thread(target=lambda: rag.search("الضمان", "2019"), daemon=True).start()  # load the search model early
    yield


app = FastAPI(title="Fursa", lifespan=lifespan)


# The screens send the chosen role with every request. This keeps the two jobs apart
# in a demo. It is not a login: a real deployment sits behind the company's own sign-in.
def only(role: str):
    def check(x_role: Annotated[str, Header()] = "analyst") -> None:
        if x_role != role:
            raise HTTPException(403, f"Switch to the {role} view to do this.")
    return Depends(check)


# ---- Tenders ------------------------------------------------------------------

NO_ENGLISH = {"title_en": None, "agency_en": None}
SORTS = {"newest": Tender.published.desc(), "oldest": Tender.published, "match": Tender.ml_fit.desc()}


def tender_row(t: Tender) -> dict:
    return {
        **setup.english().get(t.ref, NO_ENGLISH), "ref": t.ref, "title": t.title, "agency": t.agency, "activity": t.activity, "type": t.type, "sector": t.sector,
        "published": t.published.isoformat(), "fit": t.ml_fit, "predicted": t.ml_sectors, "law": rag.regime_for(t.published),
    }


@app.get("/api/tenders")
def list_tenders(
    q: str = "", sector: str = "", match: bool = False, hidden: bool = False, documents: bool = False, evaluated: bool = False,
    sort: Literal["newest", "oldest", "match"] = "newest", page: int = 1,
) -> dict:
    """match: fits our company. hidden: fits us, but the agency filed it under another sector.
    documents: we have its requirements. evaluated: someone here has already analysed it."""
    ours = company.load()["profile"]["sectors"]
    query = select(Tender)
    for word in q.split()[:6]:
        query = query.where(or_(Tender.title.icontains(word, autoescape=True), Tender.agency.icontains(word, autoescape=True), Tender.ref == word))
    if sector:
        query = query.where(Tender.sector == sector)
    if match or hidden:
        query = query.where(Tender.ml_fit >= settings().good_fit)
    if hidden:
        query = query.where(Tender.sector.not_in(ours))
    if documents:
        query = query.where(Tender.ref.in_(select(TenderDocument.tender_ref)))
    if evaluated:
        query = query.where(Tender.ref.in_(select(Assessment.tender_ref)))
    with session() as s:
        total = s.scalar(select(func.count()).select_from(query.subquery()))
        rows = s.scalars(query.order_by(SORTS[sort], Tender.ref).limit(20).offset(max(page - 1, 0) * 20)).all()
        sectors = s.scalars(select(Tender.sector).distinct().order_by(Tender.sector)).all()
        refs = [t.ref for t in rows]
        with_documents = set(s.scalars(select(TenderDocument.tender_ref).where(TenderDocument.tender_ref.in_(refs))))
        latest = newest_real(s.scalars(select(Assessment).where(Assessment.tender_ref.in_(refs))), "ref")
    return {"total": total, "sectors": sectors, "tenders": [
        {**tender_row(t), "has_documents": t.ref in with_documents, "latest": latest.get(t.ref)} for t in rows
    ]}


@app.get("/api/tenders/{ref}")
def get_tender(ref: str) -> dict:
    case = cases.build(ref, company.Changes())
    with session() as s:
        tender = s.get(Tender, ref)
        runs_here = s.scalars(select(Assessment).where(Assessment.tender_ref == ref).order_by(Assessment.version.desc())).all()
    return {**tender_row(tender), "documents": case["documents"], "requirements": case["requirements"], "assessments": [run_row(r) for r in runs_here]}


def read_upload(file: UploadFile) -> str:
    data = file.file.read(MAX_UPLOAD + 1)
    if len(data) > MAX_UPLOAD:
        raise HTTPException(413, "The file is larger than 5 MB.")
    if data.startswith(b"%PDF"):
        try:
            words = "\n".join(page.extract_text() for page in PdfReader(io.BytesIO(data)).pages[:60])
        except (PdfReadError, ValueError, KeyError) as error:
            raise HTTPException(422, "I can't open this PDF.") from error
    elif (file.filename or "").lower().endswith(".pdf"):
        raise HTTPException(422, "I can't open this PDF.")
    else:
        try:
            words = data.decode("utf-8")
        except UnicodeDecodeError as error:
            raise HTTPException(415, "Please upload a PDF or a plain text file.") from error
    if len(words.strip()) < 5:
        raise HTTPException(422, "I found no text in this file. A scanned PDF needs text recognition first.")
    return words.replace("\x00", "")[:40_000]


@app.post("/api/tenders/{ref}/documents", dependencies=[only("analyst")])
def add_document(ref: str, file: UploadFile) -> dict:
    words = read_upload(file)
    taken = [int(r["id"][1:]) for r in cases.build(ref, company.Changes())["requirements"]]
    with session() as s:
        s.add(TenderDocument(tender_ref=ref, source="uploaded", title=(file.filename or "Document")[:200],
                             text=cases.number_lines(words, max(taken, default=0) + 1)))
    return get_tender(ref)


# ---- Assessments --------------------------------------------------------------

class NewAssessment(BaseModel):
    ref: str
    changes: company.Changes = Field(default_factory=company.Changes)
    mode: Literal["live", "offline"]
    scenario: str | None = None


class Decision(BaseModel):
    action: Literal["approve", "reject", "investigate"]
    note: str = Field(default="", max_length=1000)


def run_row(r: Assessment) -> dict:
    result = r.result or {}
    return {
        **setup.english().get(r.tender_ref, NO_ENGLISH), "id": r.id, "ref": r.tender_ref, "title": r.case["tender"]["title"], "agency": r.case["tender"]["agency"], "scenario": r.scenario,
        "version": r.version, "status": r.status, "mode": r.mode, "sample": r.sample, "created_at": r.created_at.isoformat(),
        "decision": result.get("decision"), "headline": result.get("headline"), "changed": numbers.is_test(r), "changes": r.changes,
    }


def newest_real(found, key: str) -> dict[str, dict]:
    """The newest version for each key. A what-if test only counts when there is nothing else."""
    rows = sorted(map(run_row, found), key=lambda row: (not row["changed"], row["version"]))
    return {row[key]: row for row in rows}


def find_run(run_id: str) -> Assessment:
    with session() as s:
        run = s.get(Assessment, run_id)
    if not run:
        raise HTTPException(404, "I can't find that assessment.")
    return run


@app.post("/api/assessments", dependencies=[only("analyst")])
def start(body: NewAssessment) -> dict:
    if body.scenario and body.ref != next((x["ref"] for x in setup.scenarios() if x["id"] == body.scenario), None):
        raise HTTPException(422, "That scenario uses another tender.")
    run_id = runs.create(body.ref, body.changes, body.mode, body.scenario)
    runs.begin(run_id)
    return {"id": run_id}


@app.get("/api/assessments")
def list_runs(status: str = "") -> list[dict]:
    query = select(Assessment).order_by(Assessment.created_at.desc()).limit(200)
    if status:
        query = query.where(Assessment.status == status)
    with session() as s:
        return [run_row(r) for r in s.scalars(query)]


@app.get("/api/assessments/{run_id}")
def get_run(run_id: str) -> dict:
    run = find_run(run_id)
    with session() as s:
        versions = s.scalars(select(Assessment).where(Assessment.tender_ref == run.tender_ref).order_by(Assessment.version)).all()
    return {
        **run_row(run), "result": run.result, "usage": run.usage, "cost": numbers.cost(run.usage), "seconds": run.seconds, "error": run.error,
        "decisions": run.decisions, "changes": run.changes, "requirements": run.case["requirements"], "documents": run.case["documents"],
        "law": run.case["regime"], "published": run.case["tender"]["published"], "policy": run.case["company"]["finance"],
        "certifications": run.case["company"]["certifications"], "partner_names": {p["id"]: p["name"] for p in run.case["company"]["partners"]}, "articles": articles_for(run.result), "versions": [run_row(v) for v in versions],
    }


def articles_for(result: dict | None) -> dict:
    ids = [c["article_id"] for c in result["citations"]] if result else []
    return {i: rag.articles()[i] for i in ids}


@app.get("/api/assessments/{run_id}/events")
async def stream(run_id: str, request: Request, last_event_id: Annotated[int, Header()] = 0) -> StreamingResponse:
    """Server-sent events. A browser that reconnects sends the last id it saw and misses nothing."""
    await asyncio.to_thread(find_run, run_id)

    async def feed():
        last = last_event_id
        while not await request.is_disconnected():
            status = (await asyncio.to_thread(find_run, run_id)).status  # read before the events, so none are missed
            for event in await asyncio.to_thread(events.after, run_id, last):
                last = event["id"]
                yield f"id: {last}\ndata: {json.dumps(event, ensure_ascii=False)}\n\n"
            if status != "running":
                yield f"event: done\ndata: {status}\n\n"
                return
            await asyncio.sleep(0.4)

    return StreamingResponse(feed(), media_type="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@app.post("/api/assessments/{run_id}/submit", dependencies=[only("analyst")])
def submit(run_id: str) -> dict:
    runs.submit(run_id)
    return get_run(run_id)


@app.post("/api/assessments/{run_id}/continue", dependencies=[only("analyst")])
def resume(run_id: str) -> dict:
    runs.resume(run_id)
    return get_run(run_id)


@app.post("/api/assessments/{run_id}/decide", dependencies=[only("manager")])
def decide(run_id: str, body: Decision) -> dict:
    if body.action != "approve" and not body.note.strip():
        raise HTTPException(422, "Please add a short note, so the team knows why.")
    runs.decide(run_id, body.action, body.note.strip())
    return get_run(run_id)


@app.get("/api/compare")
def compare(old: str, new: str) -> list[dict]:
    a, b = find_run(old), find_run(new)
    if a.tender_ref != b.tender_ref:
        raise HTTPException(422, "Choose two versions of the same tender.")
    return numbers.differences(a, b)


@app.get("/api/assessments/{run_id}/report", response_class=HTMLResponse)
def get_report(run_id: str) -> str:
    run = find_run(run_id)
    if not run.result:
        raise HTTPException(409, "There is no recommendation yet.")
    return report.page(run, articles_for(run.result))


# ---- Company ------------------------------------------------------------------

@app.get("/api/company")
def get_company() -> dict:
    return company.load()


@app.put("/api/company/{kind}/{record_id}", dependencies=[only("analyst")])
def save_company(kind: company.Kind, record_id: str, body: dict) -> dict:
    if kind not in company.SINGLE and body.get("id") != record_id:
        raise HTTPException(422, "The id does not match.")
    if kind == "profile":  # tenders were scored for these sectors, so they change in company.json, not here
        body["sectors"] = company.load()["profile"]["sectors"]
    try:
        saved = company.save(kind, record_id if kind not in company.SINGLE else kind, body)
    except ValidationError as error:
        first = error.errors()[0]
        raise HTTPException(422, f"{' '.join(map(str, first['loc']))}: {first['msg']}") from error
    runs.note("Business Analyst", f"Changed company data: {saved.get('name', kind)}.")
    return saved


@app.delete("/api/company/{kind}/{record_id}", dependencies=[only("analyst")])
def delete_company(kind: company.Kind, record_id: str) -> dict:
    if kind in company.SINGLE:
        raise HTTPException(422, "This can be changed but not deleted.")
    with session() as s:
        s.execute(delete(CompanyRecord).where(CompanyRecord.kind == kind, CompanyRecord.id == record_id))
    return {"ok": True}


# ---- Demo ---------------------------------------------------------------------

@app.get("/api/scenarios")
def list_scenarios() -> list[dict]:
    with session() as s:
        recordings = {r.scenario: {"mode": r.mode, "recorded_at": r.recorded_at.isoformat()} for r in s.scalars(select(Recording))}
        latest = newest_real(s.scalars(select(Assessment).where(Assessment.scenario.is_not(None))), "scenario")
    return [{**x, "document": bool(x["document"]), "recording": recordings.get(x["id"]), "latest": latest.get(x["id"])} for x in setup.scenarios()]


@app.get("/api/scenarios/{scenario}/recording")
def get_recording(scenario: str) -> dict:
    with session() as s:
        found = s.get(Recording, scenario)
    if not found:
        raise HTTPException(404, "This scenario has not been recorded yet. Run it once first.")
    data = {k: v for k, v in found.data.items() if k != "case"}
    return {**data, **setup.english().get(data["ref"], NO_ENGLISH), "requirements": found.data["case"]["requirements"], "documents": found.data["case"]["documents"],
            "law": found.data["case"]["regime"], "published": found.data["case"]["tender"]["published"], "agency": found.data["case"]["tender"]["agency"],
            "articles": articles_for(data["result"]),
            "title": found.data["case"]["tender"]["title"], "mode": found.mode, "recorded_at": found.recorded_at.isoformat()}


@app.post("/api/demo/reset")
def reset_demo() -> dict:
    try:
        setup.reset()
    except RuntimeError as error:
        raise HTTPException(409, str(error)) from error
    return {"ok": True}


# ---- Numbers and health -------------------------------------------------------

@app.get("/api/dashboard")
def dashboard() -> dict:
    return numbers.dashboard()


@app.get("/api/monitoring")
def monitoring() -> dict:
    return numbers.monitoring()


@app.get("/api/settings")
def public_settings() -> dict:
    return {"live_ready": settings().live_ready, "model": settings().openai_model, "good_fit": settings().good_fit}


@app.get("/api/live")
def alive() -> dict:
    return {"ok": True}


@app.get("/api/health")
def health(ask_openai: bool = False) -> dict:
    """Add ?ask_openai=true to also ask OpenAI if the key works. That costs nothing."""
    def works(check) -> str:
        try:
            return "ok" if check() else "not ready"
        except Exception as error:  # noqa: BLE001 - a health check reports every kind of failure
            return f"problem: {type(error).__name__}"

    def database() -> bool:
        with session() as s:
            return s.execute(text("select 1")).scalar() == 1

    parts = {"database": works(database), "law search": works(rag.count), "model": works(ml.model_path().exists)}
    ready = all(v == "ok" for v in parts.values())
    parts["openai"] = "no key" if not settings().live_ready else "key set"
    if settings().live_ready and ask_openai:
        try:
            brains.client().with_options(timeout=8, max_retries=0).models.retrieve(settings().openai_model)
            parts["openai"] = "ok"
        except openai.OpenAIError as error:
            parts["openai"] = f"problem: {type(error).__name__}"
    if not ready:
        raise HTTPException(503, parts)
    return parts


if settings().frontend_dir.exists():
    app.mount("/", StaticFiles(directory=settings().frontend_dir, html=True), name="screens")
