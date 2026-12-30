"""All settings. Change them in the .env file, not in the code.

Each field below can be set in .env with the same name in capital letters:
    openai_model  ->  OPENAI_MODEL=gpt-6.2-sol
The value here is the default. Other files read a setting with settings().openai_model

Pydantic reads the .env file, and changes each text into the right type: "16" becomes the number 16.
"""

from functools import cache
from pathlib import Path
from typing import Literal

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).parent.parent.parent  # the project folder: config.py -> app -> backend -> fursa


class Settings(BaseSettings):
    """Every setting, with its type and its default value."""

    # Where to look, and what to do with extra or empty lines in .env: ignore them
    model_config = SettingsConfigDict(env_file=ROOT / ".env", extra="ignore", env_ignore_empty=True)

    # OpenAI. SecretStr hides the key if somebody prints the settings
    openai_api_key: SecretStr = SecretStr("")
    openai_base_url: str = "https://api.openai.com/v1"
    openai_model: str = "gpt-6.2-sol"
    openai_effort: str = "low"  # how much the model thinks: low, medium or high
    openai_timeout: float = 60
    openai_retries: int = 2
    openai_max_output_tokens: int = 8000

    # The agent
    agent_max_turns: int = 16  # how many times the agent may think in one evaluation
    agent_max_returns: int = 3  # how many times an answer may fail its checks
    chat_max_turns: int = 8  # how many times the agent may think about one question in the chat
    agent_step_seconds: float = 1.2  # a pause after each step of the built-in rules, so people can follow
    max_price_rise_pct: float = 10  # above this, "raise the price" becomes "don't bid"

    # The MCP server, where the agent finds its tools
    mcp_url: str = "http://localhost:8765/mcp"

    # Langfuse, which records every step
    langfuse_public_key: str = ""
    langfuse_secret_key: SecretStr = SecretStr("")
    langfuse_base_url: str = "http://localhost:3000"  # where the app sends its records
    langfuse_public_url: str = "http://localhost:3000"  # what your browser opens
    langfuse_project: str = "fursa"
    # Whose words go into the record: "demo" = only the tenders that come with the app, "all", or "none"
    trace_content: Literal["demo", "all", "none"] = "demo"

    # Rules about partners
    partner_limit_pct: float = 30  # the biggest share of the work a partner may have
    partner_rule: str = "RULE-3"  # the rule that says so
    # A requirement with one of these phrases can't be covered by a partner
    bidder_only_phrases: str = "bidder itself,partner is not accepted,commercial registration"

    # Search
    embedding_model: str = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
    search_results: int = 3  # how many rules a search returns

    # Your own files
    max_file_mb: float = 5

    # Storage
    database_url: str = "postgresql://fursa:fursa@localhost:5433/fursa_agent"
    qdrant_url: str = "http://localhost:6333"
    qdrant_collection: str = "mock_rules"
    data_dir: Path = ROOT / "data"
    try_dir: Path = ROOT / "tenders-to-upload"  # real files, ready to upload
    state_dir: Path = ROOT / "state"
    frontend_dir: Path = ROOT / "frontend" / "dist"

    @property
    def openai_key_is_set(self) -> bool:
        """Is there an OpenAI key? Without one, only the built-in rules work."""
        return bool(self.openai_api_key.get_secret_value())


@cache  # read the .env file once, and remember the result
def settings() -> Settings:
    """All settings. Every other file calls this function."""
    return Settings()
