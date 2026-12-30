"""How the app is set up, and whether every part works."""

from collections.abc import Callable

from fastapi import APIRouter
from fastapi.responses import JSONResponse
from sqlalchemy import text

from ..config import settings
from ..database.tables import open_session
from ..mcp import client as mcp_client
from ..prediction import win_model
from ..rag import rulebook
from ..tracing import recorder

router = APIRouter()


@router.get("/settings")
def public_settings() -> dict:
    """The settings that the screens need. Never a key or a password."""
    return {
        "live_ready": settings().live_ready,
        "model": settings().openai_model,
        "langfuse": settings().langfuse_public_url if recorder.langfuse_client() else None,
    }


@router.get("/tools")
def list_tools() -> list[dict]:
    """Asked from the MCP server itself, so this list is always true."""
    return [{"name": tool["name"], "description": tool["description"]} for tool in mcp_client.list_tools()]


@router.get("/health")
def health() -> JSONResponse:
    """Docker calls this to know if the app is ready. OpenAI and Langfuse are optional."""
    parts = {
        "database": _test(_database_answers),
        "rule search": _test(rulebook.index_exists),
        "MCP server": _test(mcp_client.list_tools),
        "prediction model": _test(win_model.trained_model),
    }
    is_ready = all(status == "ok" for status in parts.values())

    parts["OpenAI"] = "key set" if settings().live_ready else "no key"
    langfuse = recorder.langfuse_client()
    parts["Langfuse"] = _test(langfuse.auth_check) if langfuse else "off"
    return JSONResponse(parts, 200 if is_ready else 503)


def _test(check: Callable) -> str:
    try:
        return "ok" if check() else "not ready"
    except Exception as error:  # noqa: BLE001 - a health check reports every kind of failure
        return f"problem: {type(error).__name__}"


def _database_answers() -> bool:
    with open_session() as session:
        return session.execute(text("select 1")).scalar() == 1
