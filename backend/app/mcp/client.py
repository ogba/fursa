"""The agent's side of MCP. It can do two things: ask which tools exist, and call one.

    list_tools()                      -> [{"name": "read_tender", "description": ..., "input": ...}, ...]
    call_tool("check_team", {...}, "T-101")  -> {"met": True, "roles": [...]}

The MCP library is async, and our agent runs in a normal thread. So each function here has an
async part that talks to the server, and _run() waits for it.
"""

import asyncio
import json
from collections.abc import Coroutine
from functools import cache

import httpx2
from mcp import Client, MCPError

from ..config import settings
from ..tracing import privacy, recorder

# The app fills in this input itself. The AI model never sees it, so it can only work on the tender you chose
TENDER_ID_INPUT = "tender_id"
TIMEOUT_SECONDS = 60


class ToolCallError(Exception):
    """The input of a tool was wrong. The agent reads the message and tries again."""


class McpServerDown(Exception):
    """The MCP server does not answer. The run stops, and a person can press Continue."""


def server_address():
    """Where the MCP server is. The tests replace this with a server in memory."""
    return settings().mcp_url


# ---- Ask which tools exist ----------------------------------------------------------


@cache  # the list does not change while the server runs, so we ask only once
def list_tools() -> list[dict]:
    """The tools that the server offers: name, description, and the shape of the input."""
    answer = _run(_ask_for_tools())
    tools = []
    for tool in answer.tools:
        tools.append({"name": tool.name, "description": tool.description, "input": tool.input_schema})
    return tools


async def _ask_for_tools():
    async with Client(server_address(), read_timeout_seconds=TIMEOUT_SECONDS) as client:
        return await client.list_tools()


# ---- Call one tool --------------------------------------------------------------------


def call_tool(name: str, arguments: dict, tender_id: str) -> dict:
    """Call one tool on the MCP server and return its result."""
    # Step 1: Add the tender, if this tool needs one
    if _needs_tender_id(name):
        arguments = arguments | {TENDER_ID_INPUT: tender_id}

    message = {"method": "tools/call", "params": {"name": name, "arguments": arguments}}
    with recorder.record_step("MCP · tools/call", "span", message, metadata={"server": settings().mcp_url}) as step:
        # Step 2: Send the call. The MCP library adds our place in the Langfuse trace to it
        answer = _run(_send_call(name, arguments))

        # Step 3: Read the answer. A result is JSON, and an error is a sentence
        text = "\n".join(part.text for part in answer.content if part.type == "text")
        if answer.is_error:
            step.update(output={"isError": True, "content": text})
            step.update(level="WARNING", status_message=privacy.clean_text(text))
        else:
            result = json.loads(text)
            step.update(output={"isError": False, "content": result})

    if answer.is_error:
        raise ToolCallError(text.removeprefix(f"Error executing tool {name}: "))
    return result


async def _send_call(name: str, arguments: dict):
    async with Client(server_address(), read_timeout_seconds=TIMEOUT_SECONDS) as client:
        return await client.call_tool(name, arguments)


def _needs_tender_id(tool_name: str) -> bool:
    for tool in list_tools():
        if tool["name"] == tool_name:
            return TENDER_ID_INPUT in tool["input"]["properties"]
    return False


# ---- Wait for the async part --------------------------------------------------------------


def _run(request: Coroutine):
    """Wait for the answer. Every connection problem becomes one clear message."""
    try:
        return asyncio.run(request)
    except (MCPError, OSError, TimeoutError, httpx2.HTTPError, ExceptionGroup) as error:
        raise McpServerDown(
            "The MCP server with the tools does not answer. Check that it is running, then press Continue."
        ) from error
