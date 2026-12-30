"""How the app is set up, and whether every part works. The screens and Docker use these addresses."""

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
    langfuse_address = None
    if recorder.langfuse_client():
        langfuse_address = settings().langfuse_public_url
    return {
        "live_ready": settings().openai_key_is_set,
        "model": settings().openai_model,
        "langfuse": langfuse_address,
    }


@router.get("/tools")
def list_tools() -> list[dict]:
    """Asked from the MCP server itself, so this list is always true."""
    tools = []
    for tool in mcp_client.list_tools():
        tools.append({"name": tool["name"], "description": tool["description"]})
    return tools


@router.get("/health")
def check_health() -> JSONResponse:
    """Docker calls this to know if the app is ready. OpenAI and Langfuse are optional."""
    # Step 1: Check the parts that the app can't work without
    health_by_part = {
        "database": _describe_health(_can_reach_database),
        "rule search": _describe_health(rulebook.index_exists),
        "MCP server": _describe_health(mcp_client.list_tools),
        "prediction model": _describe_health(win_model.get_trained_model),
    }
    http_status = 200
    for part_status in health_by_part.values():
        if part_status != "ok":
            http_status = 503  # Docker reads this number as "not ready"

    # Step 2: Add the optional parts. They don't change the number
    if settings().openai_key_is_set:
        health_by_part["OpenAI"] = "key set"
    else:
        health_by_part["OpenAI"] = "no key"

    langfuse_client = recorder.langfuse_client()
    if langfuse_client:
        health_by_part["Langfuse"] = _describe_health(langfuse_client.auth_check)
    else:
        health_by_part["Langfuse"] = "off"
    return JSONResponse(health_by_part, http_status)


def _describe_health(health_check: Callable) -> str:
    """Run one check and put the result in a word. health_check is a function that we call here."""
    try:
        if health_check():
            return "ok"
        return "not ready"
    except Exception as error:  # noqa: BLE001 - a health check reports every kind of failure
        return f"problem: {type(error).__name__}"


def _can_reach_database() -> bool:
    """Send the smallest possible question to PostgreSQL."""
    with open_session() as session:
        return session.execute(text("select 1")).scalar() == 1
