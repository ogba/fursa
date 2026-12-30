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
def get_public_settings() -> dict:
    """The settings that the screens need. Never a key or a password."""
    return {
        "live_ready": settings().openai_key_is_set,
        "model": settings().openai_model,
        "langfuse": settings().langfuse_public_url if recorder.langfuse_client() else None,
    }


@router.get("/tools")
def list_tools() -> list[dict]:
    """Asked from the MCP server itself, so this list is always true."""
    return [{"name": tool["name"], "description": tool["description"]} for tool in mcp_client.list_tools()]


@router.get("/health")
def check_health() -> JSONResponse:
    """Docker calls this to know if the app is ready. OpenAI and Langfuse are optional."""
    health_by_part = {
        "database": _describe_health(_can_reach_database),
        "rule search": _describe_health(rulebook.index_exists),
        "MCP server": _describe_health(mcp_client.list_tools),
        "prediction model": _describe_health(win_model.get_trained_model),
    }
    is_ready = all(status == "ok" for status in health_by_part.values())

    health_by_part["OpenAI"] = "key set" if settings().openai_key_is_set else "no key"
    langfuse_client = recorder.langfuse_client()
    health_by_part["Langfuse"] = _describe_health(langfuse_client.auth_check) if langfuse_client else "off"
    return JSONResponse(health_by_part, 200 if is_ready else 503)


def _describe_health(health_check: Callable) -> str:
    try:
        return "ok" if health_check() else "not ready"
    except Exception as error:  # noqa: BLE001 - a health check reports every kind of failure
        return f"problem: {type(error).__name__}"


def _can_reach_database() -> bool:
    with open_session() as session:
        return session.execute(text("select 1")).scalar() == 1
