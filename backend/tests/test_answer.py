"""The checks must refuse an answer that the tools don't support."""

import pytest

from app.agent import run_manager
from app.agent.answer import Answer
from app.agent.graph import get_agent
from app.agent.guardrails import find_problems
from app.database import tender_store


@pytest.fixture
def good(analyse):
    """A correct answer for T-101, with the notebook that belongs to it."""
    run_id = analyse("T-101")
    state = get_agent().get_state(run_manager._thread_config(run_id)).values
    fields = Answer.model_fields.keys()
    answer = {k: v for k, v in state["result"].items() if k in fields}
    answer["quotes"] = [{k: q[k] for k in ("rule_id", "quote")} for q in answer["quotes"]]
    return answer, state["book"]


def check(answer: dict, book: dict) -> str:
    return " ".join(
        find_problems(
            tender_store.get_requirements(tender_store.get_tender("T-101")), book, Answer.model_validate(answer)
        )
    )


def test_a_good_answer_passes(good):
    assert check(*good) == ""


@pytest.mark.parametrize(
    "change, message",
    [
        ({"decision": "no_bid"}, "Nothing you found rules this out"),
        ({"decision": "raise_price"}, "raise_price needs"),
        ({"decision": "ask_first"}, "ask_first needs"),
        ({"decision": "bid_with_partner"}, "only then"),
        ({"cost_id": "C9"}, "There is no calculation C9"),
        ({"cost_id": ""}, "A bid needs a calculation"),
        ({"quotes": [{"rule_id": "RULE-1", "quote": "Every bidder gets a free lunch."}]}, "RULE-1"),
        ({"quotes": []}, "Quote at least one rule"),
        ({"requirements": []}, "Answer each of these once"),
        (
            {"requirements": [{"id": f"M{n}", "status": "not_met" if n == 3 else "met"} for n in range(1, 5)]},
            "the check passed",
        ),
        (
            {"requirements": [{"id": f"M{n}", "status": "met_by_partner" if n == 3 else "met"} for n in range(1, 5)]},
            "did not confirm",
        ),
    ],
)
def test_a_wrong_answer_is_refused(good, change, message):
    answer, book = good
    assert message in check(answer | change, book)


def test_a_claim_against_a_failed_check_is_refused(good):
    answer, book = good
    book["checks"]["M3"] = [{"tool": "check_team", "ok": False, "detail": "not enough people"}]
    assert "you say we meet it" in check(answer, book)


def test_a_partner_cannot_bring_our_experience(good):
    answer, book = good
    book["checks"]["M3"] = [{"tool": "check_projects", "ok": False, "detail": "0 finished projects, 2 needed"}]
    book["partners"]["R1"] = ["M3"]
    needs = [r | {"status": "met_by_partner"} if r["id"] == "M3" else r for r in answer["requirements"]]
    assert "missing experience" in check(answer | {"partner_id": "R1", "requirements": needs}, book)
