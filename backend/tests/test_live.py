"""The OpenAI path, against a small fake server. It checks what we send and how we handle errors.
It does not prove that the real service answers well. Only a real key can show that."""

import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import ClassVar

import pytest

from app import brains, offline, runs, setup
from app.company import Changes
from app.config import settings
from app.db import Assessment, session


class Fake(BaseHTTPRequestHandler):
    requests: ClassVar[list] = []
    status = 200
    case: ClassVar[dict] = {}

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        Fake.requests.append(body)
        if Fake.status != 200:
            return self.reply(Fake.status, {"error": {"message": "no", "type": "x", "code": "x"}})
        # Rebuild the log from the conversation, then let the offline rules play the model.
        outputs = {i["call_id"]: json.loads(i["output"]) for i in body["input"] if i.get("type") == "function_call_output"}
        log = [{"tool": i["name"], "args": json.loads(i["arguments"]), "result": outputs[i["call_id"]]}
               for i in body["input"] if i.get("type") == "function_call" and "error" not in outputs[i["call_id"]]]
        calls = offline.next_step(Fake.case, log, "")["items"]
        reasoning = {"type": "reasoning", "id": f"rs_{len(log)}", "summary": [], "encrypted_content": "secret"}
        output = [reasoning] + [c | {"id": f"fc_{c['call_id']}", "status": "completed"} for c in calls]
        self.reply(200, {
            "id": "resp_1", "object": "response", "created_at": 1, "model": body["model"], "status": "completed", "output": output,
            "parallel_tool_calls": True, "tool_choice": "required", "tools": [],
            "usage": {"input_tokens": 100, "input_tokens_details": {"cached_tokens": 40}, "output_tokens": 20,
                      "output_tokens_details": {"reasoning_tokens": 5}, "total_tokens": 120},
        })

    def reply(self, status, body):
        data = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *_):
        pass


@pytest.fixture
def fake(monkeypatch):
    server = HTTPServer(("127.0.0.1", 0), Fake)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch.setattr(settings(), "openai_base_url", f"http://127.0.0.1:{server.server_port}/v1")
    brains.client.cache_clear()
    Fake.requests, Fake.status = [], 200
    yield Fake
    server.shutdown()
    brains.client.cache_clear()


def live_run(fake) -> Assessment:
    ref = next(s["ref"] for s in setup.scenarios() if s["id"] == "partner")
    run_id = runs.create(ref, Changes(), "live")
    with session() as s:
        fake.case = s.get(Assessment, run_id).case
    runs.begin(run_id, wait=True)
    with session() as s:
        return s.get(Assessment, run_id)


def test_live_run_sends_the_right_things(fake):
    done = live_run(fake)
    assert done.status == "draft", done.error
    assert done.result["decision"] == "bid_with_partner"
    assert done.usage["calls"] == len(fake.requests)
    assert done.usage["input"] == 100 * len(fake.requests)
    first, last = fake.requests[0], fake.requests[-1]
    assert first["store"] is False
    assert "{max_price" not in first["instructions"]
    for tool in first["tools"]:
        assert tool["strict"] is True
        assert set(tool["parameters"]["required"]) == set(tool["parameters"]["properties"])
        assert tool["parameters"]["additionalProperties"] is False
    assert any(i.get("encrypted_content") == "secret" for i in last["input"])  # its reasoning goes back to it


@pytest.mark.parametrize(("status", "words"), [(401, "API key"), (404, "model"), (429, "limit or credit"), (500, "500")])
def test_errors_are_clear_and_the_run_is_kept(fake, status, words):
    fake.status = status
    done = live_run(fake)
    assert done.status == "failed"
    assert words in done.error
