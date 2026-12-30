"""Tests use their own database, so they never touch the demo data."""

import os

import psycopg
import pytest

MAIN = os.environ.get("DATABASE_URL", "postgresql://fursa:fursa@localhost:5433/fursa")
NAME = f"fursa_test_{os.getpid()}"
os.environ["DATABASE_URL"] = MAIN.rsplit("/", 1)[0] + f"/{NAME}"
os.environ["OPENAI_API_KEY"] = "test-key"
os.environ["OPENAI_RETRIES"] = "0"

with psycopg.connect(MAIN, autocommit=True) as db:
    db.execute(f"CREATE DATABASE {NAME}")


def pytest_unconfigure():
    with psycopg.connect(MAIN, autocommit=True) as db:
        db.execute(f"DROP DATABASE IF EXISTS {NAME} WITH (FORCE)")


@pytest.fixture(scope="session", autouse=True)
def ready():
    from app import setup
    setup.main()


@pytest.fixture(scope="session")
def api():
    from fastapi.testclient import TestClient

    from app.main import app
    with TestClient(app) as client:
        yield client
