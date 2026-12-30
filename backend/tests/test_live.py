"""The path with an AI model, against a small fake OpenAI server. No key and no cost."""

import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest
from pydantic import SecretStr

from app.agent import built_in_rules, openai_model, tool_evidence
from app.agent.state import create_initial_state
from app.config import settings
from app.database import evaluation_store, event_store

CHAT_ANSWER = {
    "type": "message",
    "id": "msg_1",
    "role": "assistant",
    "status": "completed",
    "content": [{"type": "output_text", "text": "A partner may do 30%.", "annotations": []}],
}


class FakeOpenAI(BaseHTTPRequestHandler):
    """Thinks with our written rules, but speaks like OpenAI. Its first answer is wrong on purpose."""

    status = 200
    received_requests = []
    has_sent_wrong_answer = False

    def do_POST(self):
        """The app calls this address instead of OpenAI."""
        # Step 1: Remember the request, so a test can look at it
        request_body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        FakeOpenAI.received_requests.append(request_body)
        if self.status != 200:
            self.reply(self.status, {"error": {"message": "no", "type": "x"}})
            return

        # In the chat the model may choose. The fake one searches the rules once, and then answers in words
        if request_body["tool_choice"] != "required":
            if request_body["input"][-1].get("role") == "user":
                arguments = json.dumps({"why": "To find the rule.", "query": "partners"})
                search = {"type": "function_call", "name": "search_rules", "call_id": "chat1", "arguments": arguments}
                self.reply(200, create_openai_response([search]))
            else:
                self.reply(200, create_openai_response([]) | {"output": [CHAT_ANSWER]})
            return

        # Step 2: Let the built-in rules choose the next tools
        initial_state = create_initial_state("x", "live", "T-101")
        chosen_tool_calls = built_in_rules.choose_tool_calls(
            initial_state["tender_and_company_context"], collect_evidence(request_body["input"]), ""
        )

        # Step 3: Make the first answer wrong. The guardrails must send it back
        if chosen_tool_calls[0]["name"] == "submit_answer" and not FakeOpenAI.has_sent_wrong_answer:
            FakeOpenAI.has_sent_wrong_answer = True
            wrong_answer = json.loads(chosen_tool_calls[0]["arguments"]) | {"decision": "no_bid"}
            chosen_tool_calls[0]["arguments"] = json.dumps(wrong_answer)

        self.reply(200, create_openai_response(chosen_tool_calls))

    def reply(self, status, request_body):
        data = json.dumps(request_body).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *_):
        """Quiet."""


def collect_evidence(conversation: list[dict]) -> dict:
    """Read the tool results out of the conversation, like a real model does."""
    evidence = tool_evidence.create_empty_evidence()
    tool_calls_by_id = {}
    for item in conversation:
        if item.get("type") == "function_call":
            tool_calls_by_id[item["call_id"]] = item

        if item.get("type") == "function_call_output":
            tool_call = tool_calls_by_id[item["call_id"]]
            if tool_call["name"] == "submit_answer":
                continue
            arguments = json.loads(tool_call["arguments"])
            arguments.pop("why")
            tool_evidence.record_tool_result(evidence, tool_call["name"], arguments, json.loads(item["output"]))
    return evidence


def create_openai_response(tool_calls: list[dict]) -> dict:
    """The JSON that the real OpenAI would send."""
    output = []
    for tool_call in tool_calls:
        output.append({**tool_call, "id": f"fc_{tool_call['call_id']}", "status": "completed"})
    return {
        "id": "r",
        "object": "response",
        "created_at": 0,
        "model": "m",
        "status": "completed",
        "parallel_tool_calls": True,
        "tool_choice": "required",
        "tools": [],
        "output": output,
        "usage": {
            "input_tokens": 100,
            "output_tokens": 10,
            "total_tokens": 110,
            "input_tokens_details": {"cached_tokens": 50},
            "output_tokens_details": {"reasoning_tokens": 0},
        },
    }


@pytest.fixture
def openai(monkeypatch):
    """Start the fake server, and point the app to it."""
    server = HTTPServer(("127.0.0.1", 0), FakeOpenAI)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    FakeOpenAI.status = 200
    FakeOpenAI.received_requests = []
    FakeOpenAI.has_sent_wrong_answer = False
    monkeypatch.setattr(settings(), "openai_api_key", SecretStr("test"))
    monkeypatch.setattr(settings(), "openai_base_url", f"http://127.0.0.1:{server.server_port}/v1")
    monkeypatch.setattr(settings(), "openai_retries", 0)
    openai_model.get_openai_client.cache_clear()
    yield FakeOpenAI
    server.shutdown()
    openai_model.get_openai_client.cache_clear()


def test_a_wrong_answer_goes_back_to_the_model(openai, analyse):
    evaluation_id = analyse("T-101", "live")
    evaluation = evaluation_store.get_evaluation(evaluation_id)
    assert (evaluation.status, evaluation.final_recommendation["decision"]) == ("waiting", "bid"), (
        evaluation.error_message
    )
    assert "returned" in [event["kind"] for event in event_store.list_events(evaluation_id)]
    assert evaluation.token_usage["input"] == 100 * len(openai.received_requests)
    assert openai.received_requests[0]["store"] is False


@pytest.mark.parametrize(
    "status, expected_message", [(401, "API key"), (404, "can't use the model"), (429, "credit"), (500, "error (500)")]
)
def test_openai_errors_become_clear_sentences(openai, analyse, status, expected_message):
    openai.status = status
    evaluation_id = analyse("T-101", "live")
    evaluation = evaluation_store.get_evaluation(evaluation_id)
    assert evaluation.status == "stopped" and expected_message in evaluation.error_message
