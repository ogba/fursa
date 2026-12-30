"""The whole agent: every story, the person's decision, and stopping in the middle."""

import json
from pathlib import Path

import pytest
from fastapi import HTTPException

from app.agent import evaluation_manager
from app.config import settings
from app.database import company_store, evaluation_store, event_store, tender_store
from app.database.tables import Evaluation
from app.documents import file_reader, tender_details
from app.mcp import client as mcp_client


def load_evaluation(evaluation_id: str) -> Evaluation:
    return evaluation_store.get_evaluation(evaluation_id)


def list_called_tools(evaluation_id: str) -> list[str]:
    """The names of the tools, in the order that the agent called them."""
    tool_names = []
    for event in event_store.list_events(evaluation_id):
        if event["kind"] == "tool_call":
            tool_names.append(event["tool"])
    return tool_names


@pytest.mark.parametrize(
    "tender_id, decision",
    [
        ("T-101", "bid"),
        ("T-102", "bid_with_partner"),
        ("T-103", "no_bid"),
        ("T-104", "raise_price"),
        ("T-105", "ask_first"),
        ("T-106", "bid"),
    ],
)
def test_every_tender_gets_the_right_advice(analyse, tender_id, decision):
    evaluation = load_evaluation(analyse(tender_id))
    assert (evaluation.status, evaluation.final_recommendation["decision"]) == ("waiting", decision)


def test_another_partner_limit_still_works(analyse, monkeypatch):
    monkeypatch.setattr(settings(), "partner_limit_pct", 35)
    assert load_evaluation(analyse("T-102")).final_recommendation["decision"] == "bid_with_partner"


def test_the_partner_with_a_too_big_share_is_not_chosen(analyse):
    result = load_evaluation(analyse("T-102")).final_recommendation
    assert result["partner"]["share_pct"] <= 30
    assert result["win_chance"]["win_chance_pct"] > 0


def test_a_change_in_the_company_changes_the_advice(analyse):
    assert load_evaluation(analyse("T-101")).final_recommendation["decision"] == "bid"
    for person in ("E04", "E05"):
        company_store.set_availability("employees", person, False)
    second_evaluation = load_evaluation(analyse("T-101"))
    assert second_evaluation.analysis_number == 2
    assert second_evaluation.final_recommendation["decision"] != "bid"


def test_your_own_file(analyse):
    content = (Path(__file__).parent / "example-tender.pdf").read_bytes()
    tender_id = tender_store.add_uploaded_tender("example.pdf", content)
    tender = tender_store.get_tender(tender_id)
    assert (tender["title"], tender["agency"]) == ("Question assistant for hospital staff", "Nakheel Health Group")
    assert (tender["value"], tender["closing"]) == (2_200_000, "2027-03-14")
    assert tender_store.get_tender_file(tender_id).content == content
    assert load_evaluation(analyse(tender_id)).final_recommendation["decision"] == "bid"


@pytest.mark.parametrize(
    "document_text",
    [
        "Please build a nice website for us. " * 10,
        "A tender\nAn agency\nM1. At least 1 completed project in generative AI.\nThe price will be agreed later. We need it very soon.",
        "A tender\nAn agency\nM1. At least 1 completed project in generative AI.\nContract value: SAR 900,000\nDuration: 6 months\nTeam: 2 Drone Pilots\n",
    ],
)
def test_a_file_without_enough_details_leads_to_questions(analyse, document_text):
    evaluation = load_evaluation(analyse(tender_store.add_uploaded_tender("a.txt", document_text.encode())))
    assert (evaluation.status, evaluation.final_recommendation["decision"]) == ("waiting", "ask_first"), (
        evaluation.error_message
    )
    assert evaluation.final_recommendation["questions"]


@pytest.mark.parametrize(
    "name, content",
    [("offer.docx", b"x" * 500), ("short.txt", b"hello"), ("broken.pdf", b"%PDF-1.4 nothing here" * 20)],
)
def test_bad_files_get_a_clear_message(name, content):
    with pytest.raises(ValueError, match="file"):
        file_reader.read_tender_file(name, content)


def test_agree_and_disagree_are_final(analyse):
    evaluation_id = analyse("T-101")
    evaluation_manager.apply_manager_decision(evaluation_id, "approve", "Good")
    assert load_evaluation(evaluation_id).status == "approved"
    with pytest.raises(HTTPException):
        evaluation_manager.apply_manager_decision(evaluation_id, "reject", "Changed my mind")


def test_look_again_makes_the_agent_work_more(analyse):
    evaluation_id = analyse("T-101")
    call_count_before = len(list_called_tools(evaluation_id))
    evaluation_manager.apply_manager_decision(
        evaluation_id, "look_again", "How can a bidder use a partner?", wait_until_finished=True
    )
    assert list_called_tools(evaluation_id)[call_count_before:] == ["search_rules", "compare_ways_to_deliver"]
    assert load_evaluation(evaluation_id).status == "waiting"


def test_it_continues_where_it_stopped(analyse, monkeypatch):
    real_call_tool = mcp_client.call_tool
    called_tool_names = []

    def fails_once(name, arguments, tender_id):
        """Works like the real function, but the fourth call fails."""
        called_tool_names.append(name)
        if len(called_tool_names) == 4:
            raise mcp_client.McpServerDown("The MCP server with the tools does not answer.")
        return real_call_tool(name, arguments, tender_id)

    monkeypatch.setattr(mcp_client, "call_tool", fails_once)
    evaluation_id = analyse("T-101")
    assert load_evaluation(evaluation_id).status == "stopped"
    evaluation_manager.continue_evaluation(evaluation_id, wait_until_finished=True)
    assert load_evaluation(evaluation_id).status == "waiting"
    assert called_tool_names.count("read_tender") == 1  # the finished steps are not done again


def test_continue_works_after_many_failures(analyse, monkeypatch):
    """If OpenAI is down for a while, a person may press Continue again and again. The run must survive that."""
    from app.agent import graph
    from app.agent.errors import AgentStopped

    def always_fails(*_):
        raise AgentStopped("I can't reach OpenAI.")

    evaluation_id = analyse("T-101")
    with monkeypatch.context() as broken:
        broken.setattr(graph, "get_next_action", always_fails)
        evaluation_manager.apply_manager_decision(
            evaluation_id, "look_again", "How can a bidder use a partner?", wait_until_finished=True
        )
        for _ in range(3):
            evaluation_manager.continue_evaluation(evaluation_id, wait_until_finished=True)
            assert (load_evaluation(evaluation_id).status, load_evaluation(evaluation_id).error_message) == (
                "stopped",
                "I can't reach OpenAI.",
            )
    evaluation_manager.continue_evaluation(evaluation_id, wait_until_finished=True)
    assert load_evaluation(evaluation_id).status == "waiting"


def test_a_restart_marks_working_runs_as_stopped():
    evaluation_id = evaluation_manager.create_evaluation("T-101", "offline")
    evaluation_store.mark_interrupted_evaluations_as_stopped()
    assert load_evaluation(evaluation_id).status == "stopped"
    evaluation_manager.continue_evaluation(evaluation_id, wait_until_finished=True)
    assert load_evaluation(evaluation_id).status == "waiting"


def test_the_agent_reads_what_is_in_the_file():
    """Our list and the PDF files must say the same, also when a sentence takes two lines."""
    for tender in json.loads((settings().data_dir / "tenders" / "practice.json").read_text()):
        saved_tender = tender_store.get_tender(tender["id"])
        assert [requirement["text"] for requirement in tender_store.get_requirements(saved_tender)] == tender[
            "requirements"
        ]
        contract_terms = tender_details.find_contract_terms(saved_tender["document"])
        assert (contract_terms["value"], contract_terms["months"], contract_terms["team"]) == (
            tender["value"],
            tender["months"],
            tender["team"],
        )
        assert all(requirement["page"] > 1 for requirement in tender_store.get_requirements(saved_tender))
