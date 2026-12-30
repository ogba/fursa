"""The chat about a finished evaluation, with a scripted AI model. No key and no cost."""

import json

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from pydantic import SecretStr

from app import main, setup
from app.agent import chat, evaluation_manager
from app.agent.errors import AgentStopped
from app.agent.tool_definitions import get_chat_tool_definitions
from app.config import settings
from app.database import chat_store, evaluation_store, event_store

TEAM = [{"role": "AI Engineer", "people": 1, "months": 2}]


def say(text: str) -> list[dict]:
    """The model answers in words."""
    return [{"type": "message", "role": "assistant", "content": [{"type": "output_text", "text": text}]}]


def call(tool_name: str, **arguments) -> list[dict]:
    """The model asks for one tool."""
    arguments_as_text = json.dumps({"why": "To answer you.", **arguments})
    return [
        {"type": "function_call", "name": tool_name, "call_id": f"call_{tool_name}", "arguments": arguments_as_text}
    ]


@pytest.fixture
def model(monkeypatch):
    """Give the model its replies in advance, and look at what it received."""

    class ScriptedModel:
        replies = []
        requests = []

        def reply(self, conversation, may_use_tools):
            self.requests.append({"conversation": list(conversation), "may_use_tools": may_use_tools})
            next_reply = self.replies.pop(0)
            if isinstance(next_reply, Exception):
                raise next_reply
            return {"new_conversation_items": next_reply, "token_usage": {"input": 10, "output": 2}}

    scripted_model = ScriptedModel()
    scripted_model.replies, scripted_model.requests = [], []
    monkeypatch.setattr(settings(), "openai_api_key", SecretStr("test"))
    monkeypatch.setattr(chat, "ask_openai_in_chat", scripted_model.reply)
    return scripted_model


def ask(evaluation_id: str, question: str):
    chat.ask_question(evaluation_store.get_evaluation(evaluation_id), question, wait_until_finished=True)
    return chat_store.list_questions(evaluation_id)[-1]


def kinds(question) -> list[str]:
    return [step.get("node") or step["kind"] for step in question.steps]


def test_a_simple_question_needs_no_tool(analyse, model):
    evaluation_id = analyse("T-101")
    events_before = event_store.list_events(evaluation_id)
    result_before = evaluation_store.get_evaluation(evaluation_id).final_recommendation
    model.replies = [say("Because we meet everything.")]
    question = ask(evaluation_id, "Why should we bid?")
    assert (question.status, question.answer) == ("answered", "Because we meet everything.")
    assert kinds(question) == ["think", "answered"]
    # The evaluation itself does not change
    evaluation = evaluation_store.get_evaluation(evaluation_id)
    assert (evaluation.status, evaluation.final_recommendation) == ("waiting", result_before)
    assert event_store.list_events(evaluation_id) == events_before


def test_the_question_decides_which_tools_run(analyse, model):
    evaluation_id = analyse("T-101")
    model.replies = [
        call("calculate_profit", team=TEAM, contract_value=900000, other_costs=0, partner_id=""),
        say("The margin is higher."),
    ]
    question = ask(evaluation_id, "What if the price is 900,000?")
    assert kinds(question) == ["think", "tool_call", "tool_result", "think", "answered"]
    assert question.steps[2]["ok"] and question.steps[2]["result"]["contract_value"] == 900000
    assert question.token_usage == {"input": 20, "output": 4}
    assert model.requests[1]["conversation"][-1]["type"] == "function_call_output"


def test_the_agent_remembers_the_evaluation_and_the_chat(analyse, model):
    evaluation_id = analyse("T-101")
    model.replies = [say("First answer."), say("Second answer.")]
    ask(evaluation_id, "First question")
    ask(evaluation_id, "Second question")
    conversation = json.dumps(model.requests[1]["conversation"])
    assert "read_tender" in conversation and "First question" in conversation and "First answer." in conversation


def test_a_wrong_input_goes_back_to_the_model(analyse, model):
    model.replies = [call("check_projects", requirement_id="M99", field="AI", projects_needed=1), say("Sorry.")]
    question = ask(analyse("T-101"), "Check M99")
    assert question.status == "answered" and not question.steps[2]["ok"]


def test_the_last_turn_has_no_tools(analyse, model, monkeypatch):
    monkeypatch.setattr(settings(), "chat_max_turns", 2)
    model.replies = [call("search_rules", query="partners"), say("This is what I know.")]
    assert ask(analyse("T-101"), "Partners?").status == "answered"
    assert [request["may_use_tools"] for request in model.requests] == [True, False]


def test_a_failed_question_can_be_asked_again(analyse, model):
    evaluation_id = analyse("T-101")
    model.replies = [AgentStopped("OpenAI took too long."), say("Now it works.")]
    assert ask(evaluation_id, "Why?").error_message == "OpenAI took too long."
    assert ask(evaluation_id, "Why?").answer == "Now it works."
    assert len(chat_store.list_questions(evaluation_id)) == 1  # the new question took the place of the failed one


def test_the_chat_can_not_change_the_evaluation(ready):
    names = [tool["name"] for tool in get_chat_tool_definitions()]
    assert "calculate_profit" in names
    assert "submit_answer" not in names and "note_requirements" not in names


def test_look_again_still_works_after_a_chat(analyse, model):
    evaluation_id = analyse("T-101")
    model.replies = [say("Yes."), say("Still yes.")]
    ask(evaluation_id, "Sure?")
    evaluation_manager.apply_manager_decision(evaluation_id, "look_again", "the costs", wait_until_finished=True)
    assert evaluation_store.get_evaluation(evaluation_id).status == "waiting"
    assert ask(evaluation_id, "And now?").answer == "Still yes."


def test_one_question_at_a_time(analyse, model, monkeypatch):
    evaluation_id = analyse("T-101")
    monkeypatch.setattr(chat, "_answering_evaluation_ids", {evaluation_id})
    with pytest.raises(HTTPException) as error:
        ask(evaluation_id, "Hello?")
    assert error.value.status_code == 409
    with pytest.raises(RuntimeError):
        setup.reset()


def test_the_addresses_of_the_chat(analyse, model):
    evaluation_id = analyse("T-101")
    with TestClient(main.app) as web:
        address = f"/api/runs/{evaluation_id}/chat"
        assert web.get(address).json() == []
        assert web.post(address, json={"question": "  "}).status_code == 422
        assert web.get("/api/runs/nothing/chat").status_code == 404
        model.replies = [say("Hello.")]
        ask(evaluation_id, "Hi")
        assert web.get(address).json()[0]["answer"] == "Hello."
        assert web.get(f"/api/runs/{evaluation_id}/download").json()["chat"][0]["question"] == "Hi"
        settings().openai_api_key = SecretStr("")
        assert web.post(address, json={"question": "Hi"}).status_code == 409
