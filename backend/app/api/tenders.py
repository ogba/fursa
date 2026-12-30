"""Tenders: the list, one tender, its file and logo, and uploading your own."""

from urllib.parse import quote

from fastapi import APIRouter, HTTPException, UploadFile
from fastapi.responses import FileResponse, Response

from ..agent import card_reader
from ..config import settings
from ..database import tender_store
from .runs import list_evaluation_summaries

router = APIRouter()


@router.get("/tenders")
def list_tenders() -> list[dict]:
    """Every tender with its evaluations. The list leaves out the full text, because it is long."""
    all_evaluations = list_evaluation_summaries()
    tenders = []
    for tender in tender_store.list_tenders():
        tender = tender | {"runs": _find_evaluations_of_tender(tender["id"], all_evaluations)}
        del tender["document"]
        tenders.append(tender)
    return tenders


@router.get("/tenders/{tender_id}")
def get_tender(tender_id: str) -> dict:
    tender = _find_tender(tender_id)
    return tender | {
        "requirements": tender_store.get_requirements(tender),
        "runs": _find_evaluations_of_tender(tender_id, list_evaluation_summaries()),
    }


@router.post("/tenders")
def upload_tender(file: UploadFile) -> dict:
    """Analyse your own document instead of one from the list."""
    if (file.size or 0) > settings().max_file_mb * 1_000_000:
        raise HTTPException(413, "This file is too big.")
    file_name = (file.filename or "")[-120:]
    file_content = file.file.read()
    read_tender_card_with_ai = card_reader.read_tender_card if settings().openai_key_is_set else None
    try:
        return {"id": tender_store.add_uploaded_tender(file_name, file_content, read_tender_card_with_ai)}
    except ValueError as error:
        raise HTTPException(422, str(error)) from error


@router.get("/example-files")
def list_example_files() -> list[str]:
    """Real tenders that people can download and then upload."""
    return sorted(path.name for path in settings().try_dir.glob("*.pdf"))


@router.get("/example-files/{file_name}")
def download_example_file(file_name: str) -> FileResponse:
    if file_name not in list_example_files():  # only files from our list, so nobody can read other files of the server
        raise HTTPException(404, "I can't find that file.")
    return FileResponse(settings().try_dir / file_name, filename=file_name)


@router.get("/tenders/{tender_id}/logo")
def get_tender_logo(tender_id: str) -> Response:
    logo = tender_store.get_tender_logo(tender_id)
    if not logo:
        raise HTTPException(404, "This tender has no logo.")
    return Response(logo, media_type="image/png")


@router.get("/tenders/{tender_id}/file")
def get_tender_file(tender_id: str, download: bool = False) -> Response:
    """The original file, to show it in the page or to download it."""
    _find_tender(tender_id)
    tender_file = tender_store.get_tender_file(tender_id)
    is_pdf = tender_file.name.lower().endswith(".pdf")
    show_or_download = "attachment" if download else "inline"
    return Response(
        tender_file.content,
        media_type="application/pdf" if is_pdf else "text/plain; charset=utf-8",
        headers={
            # "nosniff": the browser must not run an uploaded text file as a web page
            "X-Content-Type-Options": "nosniff",
            "Content-Disposition": f"{show_or_download}; filename*=UTF-8''{quote(tender_file.name)}",
        },
    )


def _find_evaluations_of_tender(tender_id: str, evaluations: list[dict]) -> list[dict]:
    return [evaluation for evaluation in evaluations if evaluation["tender_id"] == tender_id]


def _find_tender(tender_id: str) -> dict:
    try:
        return tender_store.get_tender(tender_id)
    except ValueError as error:
        raise HTTPException(404, "I can't find that tender.") from error
