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
from app.agent import brains, runs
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
    monkeypatch.setattr(mcp_client, "address", lambda: mcp_server.server)
    mcp_client.tools.cache_clear()
    brains.specs.cache_clear()
    setup.reset()


@pytest.fixture
def analyse():
    """Run the agent on one tender and wait for the end."""

    def go(tender_id: str, mode: str = "offline") -> str:
        run_id = runs.create(tender_id, mode)
        runs.begin(run_id, wait=True)
        return run_id

    return go
