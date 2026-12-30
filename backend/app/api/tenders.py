"""Tenders: the list, one tender, its file and logo, and uploading your own."""

from urllib.parse import quote

from fastapi import APIRouter, HTTPException, UploadFile
from fastapi.responses import FileResponse, Response

from ..agent import brains
from ..config import settings
from ..database import store
from .runs import all_runs

router = APIRouter()


@router.get("/tenders")
def list_tenders() -> list[dict]:
    found = all_runs()
    return [
        {k: v for k, v in t.items() if k != "document"} | {"runs": [r for r in found if r["tender_id"] == t["id"]]}
        for t in store.tenders()
    ]


@router.get("/tenders/{tender_id}")
def get_tender(tender_id: str) -> dict:
    try:
        tender = store.tender(tender_id)
    except ValueError as error:
        raise HTTPException(404, "I can't find that tender.") from error
    return tender | {
        "requirements": store.requirements(tender),
        "runs": [r for r in all_runs() if r["tender_id"] == tender_id],
    }


@router.post("/tenders")
def add_tender(file: UploadFile) -> dict:
    """Analyse your own document instead of one from the list."""
    if (file.size or 0) > settings().max_file_mb * 1_000_000:
        raise HTTPException(413, "This file is too big.")
    try:
        reader = brains.read_card if settings().live_ready else None
        return {"id": store.add_tender((file.filename or "")[-120:], file.file.read(), reader)}
    except ValueError as error:
        raise HTTPException(422, str(error)) from error


@router.get("/example-files")
def example_files() -> list[str]:
    """Real tenders that people can download and then upload."""
    return sorted(p.name for p in settings().try_dir.glob("*.pdf"))


@router.get("/example-files/{name}")
def example_file(name: str) -> FileResponse:
    if name not in example_files():
        raise HTTPException(404, "I can't find that file.")
    return FileResponse(settings().try_dir / name, filename=name)


@router.get("/tenders/{tender_id}/logo")
def get_logo(tender_id: str) -> Response:
    picture = store.logo(tender_id)
    if not picture:
        raise HTTPException(404, "This tender has no logo.")
    return Response(picture, media_type="image/png")


@router.get("/tenders/{tender_id}/file")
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
