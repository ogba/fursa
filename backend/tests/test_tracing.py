"""The Langfuse record: complete, in order, one trace for each run, and without secrets."""

import json
import threading
import time

import pytest
import uvicorn
from langfuse import Langfuse
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from test_live import openai  # noqa: F401 - a fixture

from app.agent import evaluation_manager
from app.config import settings
from app.database import tender_store
from app.mcp import client as mcp_client
from app.mcp import server as mcp_server
from app.tracing import privacy, recorder


class RecordedTrace:
    """Reads what would go to Langfuse."""

    def __init__(self, exporter, client):
        self.exporter, self.client = exporter, client

    def steps(self) -> list[dict]:
        """Every step in the order of its start. "inside" is the name of the step around it."""
        self.client.flush()
        spans = sorted(self.exporter.get_finished_spans(), key=lambda step: step.start_time)
        names = {step.context.span_id: step.name for step in spans}
        recorded_steps = []
        for step in spans:
            recorded_step = {"name": step.name, "trace": format(step.context.trace_id, "032x"), "inside": None}
            if step.parent:
                recorded_step["inside"] = names.get(step.parent.span_id)
            for key, value in step.attributes.items():
                recorded_step[key.removeprefix("langfuse.observation.")] = value
            recorded_steps.append(recorded_step)
        return recorded_steps

    def named(self, part: str) -> list[dict]:
        return [step for step in self.steps() if part in step["name"]]


@pytest.fixture
def record(monkeypatch):
    """Langfuse is on, but the steps stay in memory and nothing is sent."""
    exporter = InMemorySpanExporter()
    client = Langfuse(
        public_key="pk-lf-test",
        secret_key="sk-lf-test",
        base_url="http://localhost:1",
        mask=privacy.clean_for_langfuse,
        tracer_provider=TracerProvider(),
        span_exporter=exporter,
    )
    monkeypatch.setattr(client, "create_score", lambda **_: None)
    monkeypatch.setattr(recorder, "langfuse_client", lambda: client)
    yield RecordedTrace(exporter, client)
    Langfuse.shutdown(client)
    from langfuse._client.resource_manager import LangfuseResourceManager

    LangfuseResourceManager.reset()


def numbers(steps: list[dict]) -> list[int]:
    """The step numbers at the start of the names: "02 · Tool" gives 2."""
    return [int(step["name"][:2]) for step in steps if step["name"][:2].isdigit()]


def test_an_evaluation_reads_from_the_input_to_the_decision(record, analyse):
    evaluation_id = analyse("T-102")
    evaluation_manager.apply_manager_decision(evaluation_id, "approve", "Good")
    steps = record.steps()
    assert {step["trace"] for step in steps} == {recorder.trace_id_for(evaluation_id)}
    assert numbers(steps) == list(range(1, len(numbers(steps)) + 1))
    names = [step["name"] for step in steps]
    assert names[:3] == [
        "Evaluation · T-102 · Move the property service to the cloud",
        "01 · Input · request and tender",
        "02 · Built-in rules → read_tender",
    ]
    assert names[-2].endswith("Final recommendation · BID WITH PARTNER")
    assert names[-1].endswith("Human decision · approved")


def test_the_mcp_server_adds_its_steps_below_the_call(record, analyse):
    analyse("T-102")
    search, money, chance = record.named("RAG")[0], record.named("Finance")[0], record.named("ML prediction")[0]
    assert {search["inside"], money["inside"], chance["inside"]} == {"MCP · tools/call"}
    assert "Tool · read_tender" in record.named("MCP")[0]["inside"]
    found = json.loads(search["output"])
    assert all(rule["score"] > 0 and rule["text"] for rule in found.values())
    assert json.loads(money["input"])["overhead_pct"] and json.loads(chance["output"])["win_probability"] > 0


def test_every_word_to_and_from_the_model_is_there(record, openai, analyse):  # noqa: F811
    analyse("T-101", "live")
    openai_calls = [step for step in record.steps() if step["type"] == "generation"]
    assert len(openai_calls) == len(openai.received_requests)
    for openai_call, received_request in zip(openai_calls, openai.received_requests, strict=True):
        sent = json.loads(openai_call["input"])
        assert (sent["instructions"], sent["input"]) == (
            received_request["instructions"],
            privacy.remove_secrets(received_request["input"]),
        )
        assert sent["tools"] == received_request["tools"]
        assert json.loads(openai_call["output"])[0]["type"] == "function_call"
    # The first answer was wrong on purpose
    assert [step["name"].split(" · ", 2)[2] for step in record.named("Guardrail")] == [
        "attempt 1 · failed (1)",
        "attempt 2 · passed",
    ]
    assert record.named("AI correction → submit_answer")


def test_each_token_is_counted_once(record, openai, analyse):  # noqa: F811
    analyse("T-101", "live")
    usage = json.loads(record.named("AI generation")[0]["usage_details"])
    assert (usage["input"], usage["input_cached_tokens"], sum(usage.values())) == (50, 50, 110)


def test_a_stopped_evaluation_stays_one_trace(record, analyse, monkeypatch):
    real_call_tool = mcp_client.call_tool
    called_tool_names = []

    def fails_once(name, arguments, tender_id):
        called_tool_names.append(name)
        if len(called_tool_names) == 4:
            raise mcp_client.McpServerDown("The MCP server with the tools does not answer.")
        return real_call_tool(name, arguments, tender_id)

    monkeypatch.setattr(mcp_client, "call_tool", fails_once)
    evaluation_id = analyse("T-101")
    assert record.named("Evaluation")[0]["level"] == "ERROR"
    evaluation_manager.continue_evaluation(evaluation_id, wait_until_finished=True)
    evaluation_manager.apply_manager_decision(
        evaluation_id, "look_again", "How can a bidder use a partner?", wait_until_finished=True
    )
    steps = record.steps()
    parts = [step["name"] for step in steps if step["inside"] is None]
    assert parts[0].startswith("Evaluation · T-101") and parts[1].startswith("Continued after a stop")
    assert parts[2].endswith("wants further investigation") and parts[3].startswith("Further investigation")
    assert {step["trace"] for step in steps} == {recorder.trace_id_for(evaluation_id)}
    assert numbers(steps) == list(range(1, len(numbers(steps)) + 1))


def test_openai_errors_are_in_the_record(record, openai, analyse):  # noqa: F811
    openai.status = 500
    analyse("T-101", "live")
    openai_call = record.named("AI generation")[0]
    assert openai_call["level"] == "ERROR" and "error (500)" in openai_call["status_message"]


@pytest.mark.parametrize("trace_content, hidden", [("demo", True), ("all", False), ("none", True)])
def test_the_words_of_an_uploaded_tender_stay_out(record, analyse, monkeypatch, trace_content, hidden):
    monkeypatch.setattr(settings(), "trace_content", trace_content)
    document_text = (
        "Secret plan\nAn agency\nM1. At least 1 completed project in generative AI.\nWe need the purple bridge soon. "
        * 2
    )
    tender_id = tender_store.add_uploaded_tender("a.txt", document_text.encode())
    analyse(tender_id)
    everything = json.dumps(record.steps())
    assert ("purple bridge" not in everything) == hidden
    assert ("Secret plan" not in everything) == hidden
    assert record.named("Final recommendation")


def test_the_hiding_also_works_over_a_real_connection(record, analyse, monkeypatch):
    """In memory, both sides share everything. Over HTTP, the server only knows what the call carries."""
    web_server = uvicorn.Server(uvicorn.Config(mcp_server.server.streamable_http_app(), port=0, log_level="error"))
    threading.Thread(target=web_server.run, daemon=True).start()
    while not web_server.started:
        time.sleep(0.05)
    port = web_server.servers[0].sockets[0].getsockname()[1]
    monkeypatch.setattr(mcp_client, "get_server_address", lambda: f"http://127.0.0.1:{port}/mcp")
    analyse("T-101")
    assert "margin" in record.named("Finance")[0]["name"]
    assert "T-101" in json.dumps(record.named("Finance")[0])  # the labels came along
    record.exporter.clear()
    document_text = "Falcon plan\nAn agency\nM1. At least 1 completed project in generative AI.\nContract value: SAR 912,345\nDuration: 6 months\nTeam: 1 AI Engineer\n"
    analyse(tender_store.add_uploaded_tender("a.txt", document_text.encode()))
    web_server.should_exit = True
    assert record.named("Finance")[0]["name"] == "Finance · Standard team"
    everything = json.dumps(record.steps())
    assert "912345" not in everything and "0.912345" not in everything and "Falcon" not in everything


def test_keys_and_contacts_are_removed():
    text_with_secrets = {
        "a": ["sk-proj-abcdef123456", "Bearer abcdefgh12345", "postgresql://fursa:pass123@db/x"],
        "b": "write to omar@agency.gov.sa or +966 50 123 4567, budget 3,600,000 in 2027",
        "encrypted_content": "gAAAA",
    }
    cleaned_text = json.dumps(privacy.clean_for_langfuse(data=text_with_secrets))
    for secret in ("abcdef", "pass123", "omar@", "123 4567", "gAAAA"):
        assert secret not in cleaned_text
    assert "budget 3,600,000 in 2027" in cleaned_text


def test_work_outside_an_evaluation_is_not_recorded(record):
    with recorder.record_step("anything", "span") as seen:
        seen.update(output=1)
    assert record.steps() == []
