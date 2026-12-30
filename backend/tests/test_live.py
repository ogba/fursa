"""The path with an AI model, against a small fake OpenAI server. No key and no cost."""

import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest
from pydantic import SecretStr

from app.agent import built_in_rules, notebook, openai_model
from app.agent.state import create_start_state
from app.config import settings
from app.database import event_store, run_store


class FakeOpenAI(BaseHTTPRequestHandler):
    """Thinks with our written rules, but speaks like OpenAI. Its first answer is wrong on purpose."""

    status, asked, lied = 200, [], False

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        FakeOpenAI.asked.append(body)
        if self.status != 200:
            return self.reply(self.status, {"error": {"message": "no", "type": "x"}})
        book, state = notebook.new_notebook(), create_start_state("x", "live", "T-101")
        calls = {i["call_id"]: i for i in body["input"] if i.get("type") == "function_call"}
        for item in body["input"]:
            if item.get("type") == "function_call_output" and calls[item["call_id"]]["name"] != "submit_answer":
                args = json.loads(calls[item["call_id"]]["arguments"])
                args.pop("why")
                notebook.write_result(book, calls[item["call_id"]]["name"], args, json.loads(item["output"]))
        out = built_in_rules.choose_tool_calls(state["case"], book, "")
        if out[0]["name"] == "submit_answer" and not FakeOpenAI.lied:
            FakeOpenAI.lied = True
            wrong = json.loads(out[0]["arguments"]) | {"decision": "no_bid"}
            out[0]["arguments"] = json.dumps(wrong)
        self.reply(
            200,
            {
                "id": "r",
                "object": "response",
                "created_at": 0,
                "model": "m",
                "status": "completed",
                "parallel_tool_calls": True,
                "tool_choice": "required",
                "tools": [],
                "output": [{**c, "id": f"fc_{c['call_id']}", "status": "completed"} for c in out],
                "usage": {
                    "input_tokens": 100,
                    "output_tokens": 10,
                    "total_tokens": 110,
                    "input_tokens_details": {"cached_tokens": 50},
                    "output_tokens_details": {"reasoning_tokens": 0},
                },
            },
        )

    def reply(self, status, body):
        data = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *_):
        """Quiet."""


@pytest.fixture
def openai(monkeypatch):
    server = HTTPServer(("127.0.0.1", 0), FakeOpenAI)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    FakeOpenAI.status, FakeOpenAI.asked, FakeOpenAI.lied = 200, [], False
    monkeypatch.setattr(settings(), "openai_api_key", SecretStr("test"))
    monkeypatch.setattr(settings(), "openai_base_url", f"http://127.0.0.1:{server.server_port}/v1")
    monkeypatch.setattr(settings(), "openai_retries", 0)
    openai_model.openai_client.cache_clear()
    yield FakeOpenAI
    server.shutdown()
    openai_model.openai_client.cache_clear()


def test_a_wrong_answer_goes_back_to_the_model(openai, analyse):
    run_id = analyse("T-101", "live")
    run = run_store.get_run(run_id)
    assert (run.status, run.result["decision"]) == ("waiting", "bid"), run.error
    assert "returned" in [e["kind"] for e in event_store.list_events(run_id)]
    assert run.usage["input"] == 100 * len(openai.asked)
    assert openai.asked[0]["store"] is False


@pytest.mark.parametrize(
    "status, message", [(401, "API key"), (404, "can't use the model"), (429, "credit"), (500, "error (500)")]
)
def test_openai_errors_become_clear_sentences(openai, analyse, status, message):
    openai.status = status
    run_id = analyse("T-101", "live")
    run = run_store.get_run(run_id)
    assert run.status == "stopped" and message in run.error
