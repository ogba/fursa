"""The agent's side of MCP: ask the server which tools it has, and call them."""

import asyncio
import json
from functools import cache

import httpx2
from mcp import Client, MCPError

from ..config import settings
from ..tracing import recorder

HIDDEN = "tender_id"  # the app fills this in, so the agent can only work on the tender you chose


class ToolProblem(Exception):
    """The tool answered, but the input was wrong. The agent reads this and tries again."""


class ServerDown(Exception):
    """The MCP server does not answer."""


def address():
    """Where the server is. The tests replace this with a server in memory."""
    return settings().mcp_url


def _ask(question):
    async def go():
        async with Client(address(), read_timeout_seconds=60) as client:
            return await question(client)

    try:
        return asyncio.run(go())
    except (MCPError, OSError, TimeoutError, httpx2.HTTPError, ExceptionGroup) as error:
        raise ServerDown(
            "The MCP server with the tools does not answer. Check that it is running, then press Continue."
        ) from error


@cache
def tools() -> list[dict]:
    """The tools the server offers: name, description and the shape of the input."""
    found = _ask(lambda client: client.list_tools()).tools
    return [{"name": t.name, "description": t.description, "input": t.input_schema} for t in found]


def call(name: str, arguments: dict, tender_id: str) -> dict:
    schema = next(t["input"] for t in tools() if t["name"] == name)
    if HIDDEN in schema["properties"]:
        arguments = arguments | {HIDDEN: tender_id}
    sent = {"method": "tools/call", "params": {"name": name, "arguments": arguments}}
    # The MCP library sends the place in the trace along, so the server's own steps appear below this one
    with recorder.step("MCP · tools/call", "span", sent, metadata={"server": settings().mcp_url}) as seen:
        answer = _ask(lambda client: client.call_tool(name, arguments))
        text = "\n".join(part.text for part in answer.content if part.type == "text")
        seen.update(output={"isError": answer.is_error, "content": text if answer.is_error else json.loads(text)})
        if answer.is_error:
            seen.update(level="WARNING", status_message=recorder.safe(text))
    if answer.is_error:
        raise ToolProblem(text.removeprefix(f"Error executing tool {name}: "))
    return json.loads(text)
