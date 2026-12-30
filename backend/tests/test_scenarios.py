"""The five demo stories, end to end, with the offline rules. Nothing here is told the answer."""

import pytest

from app import checks, events, runs, setup, tools
from app.company import Changes
from app.db import Assessment, session

REFS = {s["id"]: s["ref"] for s in setup.scenarios()}


def run(scenario: str, **changes) -> Assessment:
    run_id = runs.create(REFS[scenario], Changes(**changes), "offline", scenario)
    runs.begin(run_id, wait=True)
    with session() as s:
        return s.get(Assessment, run_id)


@pytest.mark.parametrize(("scenario", "decision"), [
    ("strong", "bid"), ("eligibility", "no_bid"), ("partner", "bid_with_partner"), ("finance", "revise_price"), ("missing", "need_info"),
])
def test_each_scenario_ends_as_expected(scenario, decision):
    done = run(scenario)
    assert done.status == "draft", done.error
    assert done.result["decision"] == decision


def test_partner_is_within_the_legal_limit():
    assert run("partner").result["partner_id"] == "R1"  # R2 has the certificate too, but wants 40%


@pytest.mark.parametrize(("scenario", "changes", "decision"), [
    ("strong", {"unavailable_people": {"AI Engineer": 2}}, "no_bid"),
    ("strong", {"removed_certifications": ["ISO 27001"]}, "no_bid"),
    ("strong", {"extra_requirement": "The bidder must hold a CMMI Level 3 certificate."}, "no_bid"),
    ("strong", {"extra_requirement": "Everything must be of high quality."}, "need_info"),
    ("partner", {"unavailable_partners": ["R1"]}, "no_bid"),
    ("finance", {"cost_increase_pct": 30}, "no_bid"),
    ("finance", {"cost_increase_pct": -15}, "bid"),
])
def test_a_changed_input_changes_the_answer(scenario, changes, decision):
    done = run(scenario, **changes)
    assert done.status == "draft", done.error
    assert done.result["decision"] == decision


def test_a_partner_cannot_replace_our_own_registration():
    done = run("partner", removed_certifications=["Commercial Registration"])
    found = [e["result"] for e in events.after(done.id) if e["kind"] == "tool_result" and e["tool"] == "find_partners"]
    ours = next(r for r in found if not r["partner_allowed_for_this_requirement"])
    assert ours["partners"] and not any(p["usable"] for p in ours["partners"])
    assert done.result["decision"] == "no_bid"


def test_manager_can_send_it_back_and_then_approve():
    done = run("strong")
    runs.submit(done.id)
    question = "What does the law say about the initial guarantee?"
    runs.decide(done.id, "investigate", question, wait=True)
    searches = [e["args"]["query"] for e in events.after(done.id) if e["kind"] == "tool_call" and e["tool"] == "search_regulations"]
    assert question in searches  # the manager's question is really looked up
    with session() as s:
        again = s.get(Assessment, done.id)
    assert again.status == "draft", again.error
    runs.submit(done.id)
    runs.decide(done.id, "approve", "")
    with session() as s:
        final = s.get(Assessment, done.id)
    assert final.status == "approved"
    assert [d["action"] for d in final.decisions] == ["investigate", "approve"]


def test_a_stopped_run_continues_where_it_was(monkeypatch):
    real, seen = tools.TOOLS["calculate_finances"], []

    def broken(*_):
        raise RuntimeError("power cut")

    monkeypatch.setitem(tools.TOOLS, "calculate_finances", (real[0], broken))
    done = run("strong")
    assert done.status == "failed"
    monkeypatch.setitem(tools.TOOLS, "calculate_finances", real)
    reader = tools.TOOLS["read_tender"]
    monkeypatch.setitem(tools.TOOLS, "read_tender", (reader[0], lambda *a: seen.append(1) or reader[1](*a)))
    runs.resume(done.id, wait=True)
    with session() as s:
        assert s.get(Assessment, done.id).status == "draft"
    assert not seen, "it should not read the tender again"


# ---- The checker: change one thing in a good answer and it must be refused ----

def good_answer():
    done = run("strong")
    from app.agent import graph
    ledger = graph().get_state({"configurable": {"thread_id": done.id}}).values["ledger"]
    fields = tools.SubmitRecommendation.model_fields
    return done.case, ledger, {"why": "x"} | {k: v for k, v in done.result.items() if k in fields}


def test_checker_refuses_answers_the_evidence_does_not_support():
    case, ledger, answer = good_answer()

    def problems(**change):
        return checks.find_problems(case, ledger, tools.SubmitRecommendation(**(answer | change)))

    assert problems() == []
    assert problems(decision="no_bid")
    assert problems(decision="need_info")
    assert problems(decision="revise_price")
    assert problems(decision="bid_with_partner")
    assert problems(finance_id="F9")
    assert problems(partner_id="R1")
    assert problems(requirements=answer["requirements"][1:])
    assert problems(citations=[])
    assert problems(citations=[answer["citations"][0] | {"quote": "The law says whatever I want it to say."}])
    assert problems(citations=[answer["citations"][0] | {"article_id": "law-2026-41"}])
    assert problems(requirements=[answer["requirements"][0] | {"status": "not_met"}, *answer["requirements"][1:]])
