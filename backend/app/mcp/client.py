"""The agent's side of MCP. It can do two things: ask which tools exist, and call one.

    list_tools()                      -> [{"name": "read_tender", "description": ..., "input": ...}, ...]
    call_tool("check_team", {...}, "T-101")  -> {"met": True, "roles": [...]}

The MCP library is async, and our agent runs in a normal thread. So each function here has an
async part that talks to the server, and _wait_for_server() waits for it.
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
    """The MCP server does not answer. The evaluation stops, and a person can press Continue."""


def get_server_address():
    """Where the MCP server is. The tests replace this with a server in memory."""
    return settings().mcp_url


# ---- Ask which tools exist ----------------------------------------------------------


@cache  # the list does not change while the server runs, so we ask only once
def list_tools() -> list[dict]:
    """The tools that the server offers: name, description, and the shape of the input."""
    server_answer = _wait_for_server(_ask_for_tools())
    tools = []
    for tool in server_answer.tools:
        tools.append({"name": tool.name, "description": tool.description, "input": tool.input_schema})
    return tools


async def _ask_for_tools():
    """The async part of list_tools()."""
    async with Client(get_server_address(), read_timeout_seconds=TIMEOUT_SECONDS) as client:
        return await client.list_tools()


# ---- Call one tool --------------------------------------------------------------------


def call_tool(tool_name: str, arguments: dict, tender_id: str) -> dict:
    """Call one tool on the MCP server and return its result.

    tool_name and arguments come from the AI model (or the built-in rules). tender_id comes from the app.
    A wrong input raises a ToolCallError, and a server that is off raises McpServerDown.
    """
    # Step 1: Add the tender, if this tool needs one
    if TENDER_ID_INPUT in _find_tool(tool_name)["input"]["properties"]:
        arguments = arguments | {TENDER_ID_INPUT: tender_id}

    mcp_request = {"method": "tools/call", "params": {"name": tool_name, "arguments": arguments}}
    with recorder.record_step(
        "MCP · tools/call", "span", mcp_request, metadata={"server": settings().mcp_url}
    ) as trace_step:
        # Step 2: Send the call. The MCP library adds our place in the Langfuse trace to it
        server_answer = _wait_for_server(_send_tool_call(tool_name, arguments))

        # Step 3: Read the answer. A result is JSON, and an error is a sentence
        text_parts = []
        for content_part in server_answer.content:
            if content_part.type == "text":
                text_parts.append(content_part.text)
        answer_text = "\n".join(text_parts)

        if server_answer.is_error:
            trace_step.update(
                output={"isError": True, "content": answer_text},
                level="WARNING",
                status_message=privacy.clean_for_langfuse(data=answer_text),
            )
        else:
            result = json.loads(answer_text)
            trace_step.update(output={"isError": False, "content": result})

    # Step 4: Give the error to the agent, without the words that the library puts in front of it
    if server_answer.is_error:
        raise ToolCallError(answer_text.removeprefix(f"Error executing tool {tool_name}: "))
    return result


async def _send_tool_call(tool_name: str, arguments: dict):
    """The async part of call_tool()."""
    async with Client(get_server_address(), read_timeout_seconds=TIMEOUT_SECONDS) as client:
        return await client.call_tool(tool_name, arguments)


def _find_tool(tool_name: str) -> dict:
    """The description of one tool. If there is none, the agent reads the error and tries again."""
    for tool in list_tools():
        if tool["name"] == tool_name:
            return tool
    raise ToolCallError(f"There is no tool called {tool_name}.")


# ---- Wait for the async part --------------------------------------------------------------


def _wait_for_server(server_request: Coroutine):
    """Wait for the answer. Every connection problem becomes one clear message."""
    try:
        return asyncio.run(server_request)
    except (MCPError, OSError, TimeoutError, httpx2.HTTPError, ExceptionGroup) as error:
        raise McpServerDown(
            "The MCP server with the tools does not answer. Check that it is running, then press Continue."
        ) from error
