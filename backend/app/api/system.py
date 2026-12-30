"""How the app is set up, and whether every part works."""

from fastapi import APIRouter
from fastapi.responses import JSONResponse
from sqlalchemy import text

from ..config import settings
from ..database.tables import session
from ..mcp import client as mcp_client
from ..prediction import win_model
from ..rag import rulebook
from ..tracing import recorder

router = APIRouter()


@router.get("/settings")
def public_settings() -> dict:
    s = settings()
    return {
        "live_ready": s.live_ready,
        "model": s.openai_model,
        "langfuse": s.langfuse_public_url if recorder.client() else None,
    }


@router.get("/tools")
def list_tools() -> list[dict]:
    """Asked from the MCP server itself, so this list is always true."""
    return [{"name": t["name"], "description": t["description"]} for t in mcp_client.tools()]


@router.get("/health")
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
        "rule search": works(rulebook.ready),
        "MCP server": works(mcp_client.tools),
        "prediction model": works(win_model.model),
    }
    ready = all(v == "ok" for v in parts.values())
    parts |= {
        "OpenAI": "key set" if settings().live_ready else "no key",
        "Langfuse": works(recorder.client().auth_check) if recorder.client() else "off",
    }
    return JSONResponse(parts, 200 if ready else 503)
