"""The MCP server. It offers our tools to any AI agent that speaks MCP.

MCP (Model Context Protocol) is a common "plug" between agents and tools. Our agent
connects to this server, asks which tools exist, and calls them. Another MCP client
could use the same tools with no change here.

    python -m app.mcp.server
"""

import os
from collections.abc import Callable
from functools import wraps

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

from ..prediction import win_model
from ..rag import rulebook
from . import tools


def _explain(tool: Callable) -> Callable:
    """A wrong input comes back as a clear sentence, so the agent can correct itself."""

    @wraps(tool)
    def call(**given):
        try:
            return tool(**given)
        except ValueError as error:
            raise ToolError(str(error)) from error

    return call


server = MCPServer(
    "fursa-tools", instructions="Tools to decide whether to bid for a tender. They only read and calculate."
)
for tool in tools.ALL:
    server.tool()(_explain(tool))

if __name__ == "__main__":
    rulebook.dense(), rulebook.sparse(), win_model.model()  # load the models first, so the first call is fast
    server.run(
        "streamable-http", host=os.environ.get("MCP_HOST", "127.0.0.1"), port=int(os.environ.get("MCP_PORT", "8765"))
    )
