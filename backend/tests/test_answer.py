"""The checks must refuse an answer that the tools don't support."""

import pytest

from app.agent import evaluation_manager
from app.agent.answer import FinalAnswer
from app.agent.graph import get_agent
from app.agent.guardrails import find_answer_problems
from app.database import tender_store


@pytest.fixture
def good_answer(analyse):
    """A correct answer for T-101, with the evidence that belongs to it."""
    evaluation_id = analyse("T-101")
    state = get_agent().get_state(evaluation_manager._get_langgraph_config(evaluation_id)).values
    # The saved recommendation has more fields than the answer of the agent. Keep only the fields of the answer
    answer = {}
    for field_name in FinalAnswer.model_fields:
        answer[field_name] = state["final_recommendation"][field_name]
    answer["quotes"] = []
    for quote in state["final_recommendation"]["quotes"]:
        answer["quotes"].append({"rule_id": quote["rule_id"], "quote": quote["quote"]})
    return answer, state["tool_evidence"]


def check_answer(answer: dict, tool_evidence: dict) -> str:
    """All problems of an answer in one text. An empty text means: the answer is good."""
    requirements = tender_store.get_requirements(tender_store.get_tender("T-101"))
    problems = find_answer_problems(requirements, tool_evidence, FinalAnswer.model_validate(answer))
    return " ".join(problems)


def test_a_good_answer_passes(good_answer):
    assert check_answer(*good_answer) == ""


@pytest.mark.parametrize(
    "wrong_fields, expected_problem",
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
            {
                "requirements": [
                    {"id": f"M{number}", "status": "not_met" if number == 3 else "met"} for number in range(1, 5)
                ]
            },
            "the check passed",
        ),
        (
            {
                "requirements": [
                    {"id": f"M{number}", "status": "met_by_partner" if number == 3 else "met"} for number in range(1, 5)
                ]
            },
            "did not confirm",
        ),
    ],
)
def test_a_wrong_answer_is_refused(good_answer, wrong_fields, expected_problem):
    answer, tool_evidence = good_answer
    assert expected_problem in check_answer(answer | wrong_fields, tool_evidence)


def test_a_claim_against_a_failed_check_is_refused(good_answer):
    answer, tool_evidence = good_answer
    tool_evidence["requirement_checks"]["M3"] = [
        {"tool_name": "check_team", "passed": False, "failure_reason": "not enough people"}
    ]
    assert "you say we meet it" in check_answer(answer, tool_evidence)


def test_a_partner_cannot_bring_our_experience(good_answer):
    answer, tool_evidence = good_answer
    tool_evidence["requirement_checks"]["M3"] = [
        {"tool_name": "check_projects", "passed": False, "failure_reason": "0 finished projects, 2 needed"}
    ]
    tool_evidence["requirements_covered_by_partner"]["R1"] = ["M3"]
    requirements = []
    for requirement in answer["requirements"]:
        if requirement["id"] == "M3":
            requirement = {"id": "M3", "status": "met_by_partner"}
        requirements.append(requirement)
    assert "missing experience" in check_answer(
        answer | {"partner_id": "R1", "requirements": requirements}, tool_evidence
    )
