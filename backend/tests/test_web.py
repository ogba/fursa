"""The API that the screens use, and the Langfuse record."""

from contextlib import contextmanager

import pytest
from fastapi.testclient import TestClient

from app import main, tracing


@pytest.fixture
def web():
    with TestClient(main.app) as client:
        yield client


def test_choose_watch_decide_and_download(web, analyse):
    assert len(web.get("/api/tenders").json()) == 6
    run_id = analyse("T-101")
    feed = web.get(f"/api/runs/{run_id}/events").text
    assert "read_tender" in feed and "event: done" in feed
    assert web.post(f"/api/runs/{run_id}/decide", json={"action": "reject", "note": " "}).status_code == 422
    assert web.post(f"/api/runs/{run_id}/decide", json={"action": "approve"}).json()["status"] == "approved"
    file = web.get(f"/api/runs/{run_id}/download").json()
    assert file["tender"]["document"] and file["steps"] and file["run"]["result"]


def test_history_knows_the_last_result(web, analyse):
    analyse("T-104")
    second = analyse("T-104")
    assert web.get(f"/api/runs/{second}").json()["previous"]["decision"] == "raise_price"
    assert [r["number"] for r in web.get("/api/runs").json()] == [2, 1]


def test_your_own_file(web):
    good = web.post("/api/tenders", files={"file": ("a.txt", web.get("/api/example-file").content)})
    assert good.json() == {"id": "MY-1"}
    assert web.get("/api/tenders/MY-1").json()["requirements"][0]["id"] == "M1"
    assert web.post("/api/tenders", files={"file": ("a.docx", b"x" * 200)}).status_code == 422


def test_problems_have_clear_answers(web):
    assert web.get("/api/tenders/company").status_code == 404
    assert web.get("/api/runs/nothing").status_code == 404
    assert web.post("/api/runs", json={"tender_id": "T-101", "mode": "live"}).status_code == 409
    assert web.put("/api/company/employees/E99", json={"available": False}).status_code == 404


def test_health_and_tools(web):
    assert web.get("/api/health").json()["MCP server"] == "ok"
    assert len(web.get("/api/tools").json()) == 9


def test_langfuse_gets_nested_steps(analyse, monkeypatch):
    seen, depth = [], []

    class FakeLangfuse:
        @contextmanager
        def start_as_current_observation(self, name, as_type, **_):
            seen.append((len(depth), as_type, name))
            depth.append(name)
            yield tracing._Nothing()
            depth.pop()

        def flush(self): ...

    monkeypatch.setattr(tracing, "client", lambda: FakeLangfuse())
    run_id = analyse("T-101")
    assert seen[0] == (0, "agent", "Tender T-101")
    assert (1, "tool", "read_tender") in seen and (1, "guardrail", "check") in seen
    assert tracing.link(run_id).endswith(tracing.trace_id(run_id))
