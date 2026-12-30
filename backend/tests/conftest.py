"""The tests use their own database and search index, so they never touch your demo."""

import os

server = os.environ.get("DATABASE_URL", "postgresql://fursa:fursa@localhost:5433/x").rsplit("/", 1)[0]
os.environ |= {
    "DATABASE_URL": f"{server}/fursa_test",
    "QDRANT_COLLECTION": "mock_rules_test",
    "AGENT_STEP_SECONDS": "0",
    "OPENAI_API_KEY": "",
    "LANGFUSE_PUBLIC_KEY": "",
    "LANGFUSE_SECRET_KEY": "",
}

import pytest

from app import setup
from app.agent import evaluation_manager, tool_definitions
from app.config import Settings, settings
from app.mcp import client as mcp_client
from app.mcp import server as mcp_server
from app.rag import rulebook

Settings.model_config["env_file"] = None
settings.cache_clear()


@pytest.fixture(scope="session", autouse=True)
def ready():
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
