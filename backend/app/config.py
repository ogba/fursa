"""All settings. Change them in the .env file, not in the code."""

from datetime import date
from functools import cache
from pathlib import Path

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).parent.parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ROOT / ".env", extra="ignore", env_ignore_empty=True)

    # OpenAI
    openai_api_key: SecretStr = SecretStr("")
    openai_base_url: str = "https://api.openai.com/v1"
    openai_model: str = "gpt-6.2-sol"
    openai_effort: str = "low"
    openai_timeout: float = 60
    openai_retries: int = 2
    openai_max_output_tokens: int = 8000
    # US dollars per million tokens. Only used to estimate cost on the monitoring page.
    price_input: float = 2.0
    price_cached: float = 0.1
    price_output: float = 10.0

    # The agent
    agent_max_turns: int = 16
    agent_max_returns: int = 3  # how many times a recommendation may fail its checks
    max_price_rise_pct: float = 10  # above this, "raise the price" becomes "no bid"

    # Procurement rules
    law_2026_start: date = date(2027, 1, 2)  # 120 days after Royal Decree M/76 was published
    subcontract_limit_2019: float = 30
    subcontract_limit_2026: float = 50
    subcontract_article_2019: str = "regulations-2019-118"
    subcontract_article_2026: str = "regulations-2026-142"
    bidder_only_phrases: str = "bidder itself,partner is not accepted,commercial registration"

    # Search
    embedding_model: str = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
    search_results: int = 6
    chunk_size: int = 900

    # Data
    dataset_url: str = "https://huggingface.co/datasets/chaliasif/etimad-tender-titles/resolve/main"
    dataset_files: str = (
        "train,test,updates/2026-10-13,updates/2026-10-19,updates/2026-10-26,updates/2026-11-02,updates/2026-11-09,"
        "updates/2026-11-16,updates/2026-11-23,updates/2026-12-07,updates/2026-12-23"
    )
    download_tries: int = 4
    good_fit: float = 0.5  # tenders at or above this count as "matches us"

    # Storage
    database_url: str = "postgresql://fursa:fursa@localhost:5433/fursa"
    qdrant_url: str = "http://localhost:6333"
    qdrant_collection: str = "regulations"
    data_dir: Path = ROOT / "data"
    state_dir: Path = ROOT / "state"
    frontend_dir: Path = ROOT / "frontend" / "dist"

    @property
    def live_ready(self) -> bool:
        return bool(self.openai_api_key.get_secret_value())

    def subcontract_rule(self, regime: str) -> tuple[float, str]:
        """The most one subcontractor may take (%), and the article that says so."""
        if regime == "2019":
            return self.subcontract_limit_2019, self.subcontract_article_2019
        return self.subcontract_limit_2026, self.subcontract_article_2026


@cache
def settings() -> Settings:
    return Settings()
