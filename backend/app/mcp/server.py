"""The MCP server. It offers our tools to any AI agent that speaks MCP.

MCP (Model Context Protocol) is a common "plug" between agents and tools. Our agent connects to
this server, asks which tools exist, and calls them. Another MCP client could use the same tools
with no change here.

It runs in its own container:   python -m app.mcp.server
"""

import os
from collections.abc import Callable
from functools import wraps

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

from ..prediction import win_model
from ..rag import rulebook
from ..tracing import recorder
from . import tools


def with_clear_errors(tool: Callable) -> Callable:
    """Send the message of a ValueError to the agent, so it can correct its input.

    For safety, the MCP library hides the text of every error except a ToolError. Our tools use
    ValueError for wrong input, so we translate it here. All other errors stay hidden.

    This is a function that gets a function and returns a new one: the same tool, with a try around it.
    """

    @wraps(tool)  # keeps the name, the description and the input types: the library reads them
    def run_tool_with_clear_errors(**arguments):
        try:
            return tool(**arguments)
        except ValueError as error:
            raise ToolError(str(error)) from error

    return run_tool_with_clear_errors


async def keep_trace_labels(request, handle_request):
    """Runs around every request. It keeps our steps in the same Langfuse trace as the app.

    The app sends labels with each call: which evaluation it belongs to, and what must stay hidden.
    Without this, the words of a private tender could reach Langfuse from this server.
    """
    with recorder.use_labels_from_app(request.meta):
        return await handle_request(request)


# Step 1: Create the server
server = MCPServer(
    "fursa-tools",
    instructions="Tools to decide whether to bid for a tender. They only read and calculate.",
    middleware=[keep_trace_labels],
)

# Step 2: Register every tool. The library reads the function's name, its docstring and its input
# types. A client gets these three things when it asks which tools exist.
server.add_tool(with_clear_errors(tools.read_tender))
server.add_tool(with_clear_errors(tools.note_requirements))
server.add_tool(with_clear_errors(tools.search_rules))
server.add_tool(with_clear_errors(tools.check_certificates))
server.add_tool(with_clear_errors(tools.check_team))
server.add_tool(with_clear_errors(tools.check_projects))
server.add_tool(with_clear_errors(tools.find_partner))
server.add_tool(with_clear_errors(tools.calculate_profit))
server.add_tool(with_clear_errors(tools.compare_ways_to_deliver))
server.add_tool(with_clear_errors(tools.predict_win_chance))


def main() -> None:
    """Start the server. Docker runs this in the container "mcp"."""
    # Load the models before the first call, so the first call is fast
    rulebook.get_meaning_model()
    rulebook.get_exact_words_model()
    win_model.get_trained_model()

    # Step 3: Wait for calls over HTTP
    host = os.environ.get("MCP_HOST", "127.0.0.1")
    port = int(os.environ.get("MCP_PORT", "8765"))
    server.run("streamable-http", host=host, port=port)


if __name__ == "__main__":
    main()
