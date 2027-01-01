"""Pytest reads this file first. It prepares what all tests need.

The tests use their own database and search index, so they never touch your demo. No key is needed.

    ready     once: create the test database and the search index
    fresh     before every test: delete everything and load the first data again
    analyse   a function for the tests: run the agent on one tender
"""

import os

# This must come before the imports from app, because they read the settings
server = os.environ.get("DATABASE_URL", "postgresql://fursa:fursa@localhost:5433/x").rsplit("/", 1)[0]
os.environ |= {
    "DATABASE_URL": f"{server}/fursa_test",
    "QDRANT_COLLECTION": "mock_rules_test",
    "AGENT_STEP_SECONDS": "0",
    "OPENAI_API_KEY": "",
    "LANGFUSE_PUBLIC_KEY": "",
    "LANGFUSE_SECRET_KEY": "",
    "TRACE_CONTENT": "demo",
}

import pytest

from app import setup
from app.agent import evaluation_manager, tool_definitions
from app.config import Settings, settings
from app.mcp import client as mcp_client
from app.mcp import server as mcp_server
from app.rag import rulebook

# Your .env file must not change the tests
Settings.model_config["env_file"] = None
settings.cache_clear()


@pytest.fixture(scope="session", autouse=True)
def ready():
    """Create the test database and the search index."""
    setup.create_database()
    rulebook.build_index()


@pytest.fixture(autouse=True)
def fresh(monkeypatch):
    """Every test starts with fresh data. The MCP server runs in memory: the same protocol, without a network."""
    monkeypatch.setattr(mcp_client, "get_server_address", lambda: mcp_server.server)
    mcp_client.list_tools.cache_clear()
    tool_definitions.get_tool_definitions.cache_clear()
    setup.reset()


@pytest.fixture
def analyse():
    """Run the agent on one tender and wait for the end."""

    def run_agent(tender_id: str, execution_mode: str = "offline") -> str:
        evaluation_id = evaluation_manager.create_evaluation(tender_id, execution_mode)
        evaluation_manager.start_evaluation(evaluation_id, wait_until_finished=True)
        return evaluation_id

    return run_agent


@pytest.fixture
def fourth_tool_call_fails(monkeypatch) -> list[str]:
    """The MCP server is off for one call. Returns the names of all called tools."""
    real_call_tool = mcp_client.call_tool
    called_tool_names = []

    def fails_once(name, arguments, tender_id):
        called_tool_names.append(name)
        if len(called_tool_names) == 4:
            raise mcp_client.McpServerDown("The MCP server with the tools does not answer.")
        return real_call_tool(name, arguments, tender_id)

    monkeypatch.setattr(mcp_client, "call_tool", fails_once)
    return called_tool_names
