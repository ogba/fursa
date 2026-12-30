"""The whole agent: every story, the person's decision, and stopping in the middle."""

import json
from pathlib import Path

import pytest
from fastapi import HTTPException

from app.agent import runs
from app.config import settings
from app.database import events, store
from app.database.tables import Run, session
from app.documents import reader
from app.mcp import client as mcp_client


def load(run_id: str) -> Run:
    with session() as s:
        return s.get(Run, run_id)


def used(run_id: str) -> list[str]:
    return [e["tool"] for e in events.after(run_id) if e["kind"] == "tool_call"]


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
    run = load(analyse(tender_id))
    assert (run.status, run.result["decision"]) == ("waiting", decision)


def test_another_partner_limit_still_works(analyse, monkeypatch):
    monkeypatch.setattr(settings(), "partner_limit_pct", 35)
    assert load(analyse("T-102")).result["decision"] == "bid_with_partner"


def test_the_partner_with_a_too_big_share_is_not_chosen(analyse):
    result = load(analyse("T-102")).result
    assert result["partner"]["share_pct"] <= 30
    assert result["win_chance"]["win_chance_pct"] > 0


def test_a_change_in_the_company_changes_the_advice(analyse):
    assert load(analyse("T-101")).result["decision"] == "bid"
    for person in ("E04", "E05"):
        store.set_available("employees", person, False)
    second = load(analyse("T-101"))
    assert second.number == 2
    assert second.result["decision"] != "bid"


def test_your_own_file(analyse):
    content = (Path(__file__).parent / "example-tender.pdf").read_bytes()
    tender_id = store.add_tender("example.pdf", content)
    tender = store.tender(tender_id)
    assert (tender["title"], tender["agency"]) == ("Question assistant for hospital staff", "Nakheel Health Group")
    assert (tender["value"], tender["closing"]) == (2_200_000, "2027-03-14")
    assert store.file(tender_id).content == content
    assert load(analyse(tender_id)).result["decision"] == "bid"


@pytest.mark.parametrize(
    "text",
    [
        "Please build a nice website for us. " * 10,
        "A tender\nAn agency\nM1. At least 1 completed project in generative AI.\nThe price will be agreed later. We need it very soon.",
        "A tender\nAn agency\nM1. At least 1 completed project in generative AI.\nContract value: SAR 900,000\nDuration: 6 months\nTeam: 2 Drone Pilots\n",
    ],
)
def test_a_file_without_enough_details_leads_to_questions(analyse, text):
    run = load(analyse(store.add_tender("a.txt", text.encode())))
    assert (run.status, run.result["decision"]) == ("waiting", "ask_first"), run.error
    assert run.result["questions"]


@pytest.mark.parametrize(
    "name, content",
    [("offer.docx", b"x" * 500), ("short.txt", b"hello"), ("broken.pdf", b"%PDF-1.4 nothing here" * 20)],
)
def test_bad_files_get_a_clear_message(name, content):
    with pytest.raises(ValueError, match="file"):
        reader.read_file(name, content)


def test_agree_and_disagree_are_final(analyse):
    run_id = analyse("T-101")
    runs.decide(run_id, "approve", "Good")
    assert load(run_id).status == "approved"
    with pytest.raises(HTTPException):
        runs.decide(run_id, "reject", "Changed my mind")


def test_look_again_makes_the_agent_work_more(analyse):
    run_id = analyse("T-101")
    before = len(used(run_id))
    runs.decide(run_id, "look_again", "How can a bidder use a partner?", wait=True)
    assert used(run_id)[before:] == ["search_rules", "compare_ways_to_deliver"]
    assert load(run_id).status == "waiting"


def test_it_continues_where_it_stopped(analyse, monkeypatch):
    real, count = mcp_client.call, []

    def fails_once(name, args, tender_id):
        count.append(name)
        if len(count) == 4:
            raise mcp_client.ServerDown("The MCP server with the tools does not answer.")
        return real(name, args, tender_id)

    monkeypatch.setattr(mcp_client, "call", fails_once)
    run_id = analyse("T-101")
    assert load(run_id).status == "stopped"
    runs.resume(run_id, wait=True)
    assert load(run_id).status == "waiting"
    assert count.count("read_tender") == 1  # the finished steps are not done again


def test_a_restart_marks_working_runs_as_stopped():
    run_id = runs.create("T-101", "offline")
    runs.mark_stopped()
    assert load(run_id).status == "stopped"
    runs.resume(run_id, wait=True)
    assert load(run_id).status == "waiting"


def test_the_agent_reads_what_is_in_the_file():
    """Our list and the PDF files must say the same, also when a sentence takes two lines."""
    for t in json.loads((settings().data_dir / "tenders" / "practice.json").read_text()):
        saved = store.tender(t["id"])
        assert [r["text"] for r in store.requirements(saved)] == t["requirements"]
        terms = reader.contract(saved["document"])
        assert (terms["value"], terms["months"], terms["team"]) == (t["value"], t["months"], t["team"])
        assert all(r["page"] > 1 for r in store.requirements(saved))
