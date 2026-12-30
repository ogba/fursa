"""Tenders: the list, one tender, its file and logo, and uploading your own."""

from urllib.parse import quote

from fastapi import APIRouter, HTTPException, UploadFile
from fastapi.responses import FileResponse, Response

from ..agent import card_reader
from ..config import settings
from ..database import tender_store
from .runs import run_summaries

router = APIRouter()


@router.get("/tenders")
def list_tenders() -> list[dict]:
    """Every tender with its runs. The list leaves out the full text, because it is long."""
    all_runs = run_summaries()
    tenders = []
    for tender in tender_store.list_tenders():
        tender = tender | {"runs": _runs_of(tender["id"], all_runs)}
        del tender["document"]
        tenders.append(tender)
    return tenders


@router.get("/tenders/{tender_id}")
def get_tender(tender_id: str) -> dict:
    tender = _find_tender(tender_id)
    return tender | {
        "requirements": tender_store.get_requirements(tender),
        "runs": _runs_of(tender_id, run_summaries()),
    }


@router.post("/tenders")
def add_tender(file: UploadFile) -> dict:
    """Analyse your own document instead of one from the list."""
    if (file.size or 0) > settings().max_file_mb * 1_000_000:
        raise HTTPException(413, "This file is too big.")
    name = (file.filename or "")[-120:]
    content = file.file.read()
    read_card_with_ai = card_reader.read_card if settings().live_ready else None
    try:
        return {"id": tender_store.add_uploaded_tender(name, content, read_card_with_ai)}
    except ValueError as error:
        raise HTTPException(422, str(error)) from error


@router.get("/example-files")
def example_files() -> list[str]:
    """Real tenders that people can download and then upload."""
    return sorted(path.name for path in settings().try_dir.glob("*.pdf"))


@router.get("/example-files/{name}")
def example_file(name: str) -> FileResponse:
    if name not in example_files():  # only files from our list, so nobody can read other files of the server
        raise HTTPException(404, "I can't find that file.")
    return FileResponse(settings().try_dir / name, filename=name)


@router.get("/tenders/{tender_id}/logo")
def get_logo(tender_id: str) -> Response:
    logo = tender_store.get_logo(tender_id)
    if not logo:
        raise HTTPException(404, "This tender has no logo.")
    return Response(logo, media_type="image/png")


@router.get("/tenders/{tender_id}/file")
def get_file(tender_id: str, download: bool = False) -> Response:
    """The original file, to show it in the page or to download it."""
    _find_tender(tender_id)
    file = tender_store.get_file(tender_id)
    is_pdf = file.name.lower().endswith(".pdf")
    show_or_download = "attachment" if download else "inline"
    return Response(
        file.content,
        media_type="application/pdf" if is_pdf else "text/plain; charset=utf-8",
        headers={
            # "nosniff": the browser must not run an uploaded text file as a web page
            "X-Content-Type-Options": "nosniff",
            "Content-Disposition": f"{show_or_download}; filename*=UTF-8''{quote(file.name)}",
        },
    )


def _runs_of(tender_id: str, runs: list[dict]) -> list[dict]:
    return [run for run in runs if run["tender_id"] == tender_id]


def _find_tender(tender_id: str) -> dict:
    try:
        return tender_store.get_tender(tender_id)
    except ValueError as error:
        raise HTTPException(404, "I can't find that tender.") from error
