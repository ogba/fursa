import json
import time
from datetime import date
from pathlib import Path

import pytest
from sqlalchemy import func, select

from app import rag, setup
from app.db import Tender, TenderDocument, session

MANAGER = {"X-Role": "manager"}
STRONG = "261239003255"
NOT_ELIGIBLE = "261039004254"
QUESTIONS = json.loads((Path(__file__).parent / "search_questions.json").read_text())


@pytest.mark.parametrize("q", QUESTIONS, ids=[str(n) for n in range(len(QUESTIONS))])
def test_search_finds_the_right_article(q):
    found = rag.search(q["ask"], q["regime"])
    assert {a["id"] for a in found} & set(q["want"])
    assert all(a["regime"] in (q["regime"], "both") for a in found)


def test_the_publish_date_picks_the_law():
    assert rag.regime_for(date(2027, 1, 1)) == "2019"
    assert rag.regime_for(date(2027, 1, 2)) == "2026"


def counts():
    with session() as s:
        return [s.scalar(select(func.count()).select_from(t)) for t in (Tender, TenderDocument)] + [rag.count()]


def test_setup_twice_adds_nothing():
    before = counts()
    setup.main()
    assert counts() == before


def wait(api, run_id):
    for _ in range(100):
        run = api.get(f"/api/assessments/{run_id}").json()
        if run["status"] != "running":
            return run
        time.sleep(0.1)
    raise AssertionError("still running")


def test_the_whole_story_through_the_api(api):
    assert api.get("/api/health").status_code == 200
    before = api.get("/api/dashboard").json()
    run_id = api.post("/api/assessments", json={"ref": STRONG, "mode": "offline", "scenario": "strong"}).json()["id"]
    run = wait(api, run_id)
    assert run["status"] == "draft"
    stream = api.get(f"/api/assessments/{run_id}/events").text
    assert '"kind": "recommendation"' in stream
    assert "event: done" in stream
    last = int([x for x in stream.splitlines() if x.startswith("id: ")][-1][4:])
    assert "data: {" not in api.get(f"/api/assessments/{run_id}/events", headers={"Last-Event-ID": str(last)}).text

    assert api.post(f"/api/assessments/{run_id}/decide", json={"action": "approve"}, headers=MANAGER).status_code == 409
    assert api.post(f"/api/assessments/{run_id}/submit").json()["status"] == "pending"
    assert api.post(f"/api/assessments/{run_id}/decide", json={"action": "approve"}).status_code == 403
    assert api.post(f"/api/assessments/{run_id}/decide", json={"action": "reject"}, headers=MANAGER).status_code == 422
    assert api.post(f"/api/assessments/{run_id}/decide", json={"action": "approve"}, headers=MANAGER).json()["status"] == "approved"
    after = api.get("/api/dashboard").json()
    assert after["statuses"]["approved"] == before["statuses"]["approved"] + 1
    assert after["approved_value"] > before["approved_value"]
    assert "Bid" in api.get(f"/api/assessments/{run_id}/report").text

    second = api.post("/api/assessments", json={"ref": STRONG, "mode": "offline", "changes": {"unavailable_people": {"AI Engineer": 2}}}).json()["id"]
    wait(api, second)
    rows = {r["name"]: r for r in api.get(f"/api/compare?old={run_id}&new={second}").json()}
    assert rows["Recommendation"] == {"name": "Recommendation", "old": "Bid", "new": "Don't bid", "changed": True}
    assert api.get("/api/scenarios/strong/recording").json()["mode"] == "offline"
    assert api.get("/api/monitoring").json()["tools"]


def decided(api, ref, action, **more):
    run_id = api.post("/api/assessments", json={"ref": ref, "mode": "offline", **more}).json()["id"]
    wait(api, run_id)
    api.post(f"/api/assessments/{run_id}/submit")
    return api.post(f"/api/assessments/{run_id}/decide", json={"action": action, "note": "Test"}, headers=MANAGER).json()


def test_the_overview_counts_each_tender_once(api):
    decided(api, STRONG, "approve")
    before = api.get("/api/dashboard").json()
    decided(api, STRONG, "approve")  # a second version of the same tender
    decided(api, STRONG, "approve", changes={"cost_increase_pct": 1})  # a what-if test
    after = api.get("/api/dashboard").json()
    assert (after["statuses"], after["approved_value"]) == (before["statuses"], before["approved_value"])


def test_agreeing_with_do_not_bid_is_not_an_approved_bid(api):
    decided(api, NOT_ELIGIBLE, "reject")
    before = api.get("/api/dashboard").json()
    assert decided(api, NOT_ELIGIBLE, "approve")["decision"] == "no_bid"
    after = api.get("/api/dashboard").json()
    assert (after["statuses"], after["approved_value"]) == (before["statuses"], before["approved_value"])


def test_a_what_if_test_is_not_shown_as_the_latest_answer(api):
    real = decided(api, STRONG, "approve")
    test = api.post("/api/assessments", json={"ref": STRONG, "mode": "offline", "changes": {"unavailable_people": {"AI Engineer": 2}}}).json()["id"]
    assert wait(api, test)["changed"]
    assert api.get(f"/api/tenders?q={STRONG}").json()["tenders"][0]["latest"]["id"] == real["id"]


def test_upload_company_edit_and_reset(api):
    before = counts()
    file = {"file": ("extra.txt", b"The bidder must hold a CMMI Level 3 certificate.")}
    needs = api.post(f"/api/tenders/{STRONG}/documents", files=file).json()["requirements"]
    assert needs[-1]["id"] == "M5"
    assert api.post(f"/api/tenders/{STRONG}/documents", files={"file": ("x.png", b"\x89PNG\xff\xff")}).status_code == 415
    assert api.post(f"/api/tenders/{STRONG}/documents", files={"file": ("fake.pdf", b"hello")}).status_code == 422
    person = api.get("/api/company").json()["employees"][0]
    assert api.put(f"/api/company/employees/{person['id']}", json=person | {"available": False}).status_code == 200
    assert api.put(f"/api/company/employees/{person['id']}", json=person | {"monthly_cost": -5}).status_code == 422
    assert api.post("/api/demo/reset").status_code == 200
    assert api.get("/api/company").json()["employees"][0] == person
    assert counts() == before
    assert len(api.get("/api/assessments").json()) == 3


def test_search_and_filters(api):
    everything = api.get("/api/tenders").json()["total"]
    match = api.get("/api/tenders?match=true").json()["total"]
    hidden = api.get("/api/tenders?hidden=true").json()["total"]
    assert everything > match > hidden > 0
    assert api.get("/api/tenders?q=100%25").status_code == 200
    assert api.get(f"/api/tenders?q={STRONG}").json()["total"] == 1
    assert api.get("/api/tenders/nope").status_code == 404


def test_the_tender_list_can_be_narrowed_and_sorted(api):
    ready = api.get("/api/tenders?documents=true").json()
    assert ready["total"] >= 7 and all(t["has_documents"] for t in ready["tenders"])
    seen = api.get("/api/tenders?evaluated=true").json()
    assert seen["total"] >= 3 and all(t["latest"]["status"] for t in seen["tenders"])
    scores = [t["fit"] for t in api.get("/api/tenders?sort=match").json()["tenders"]]
    assert scores == sorted(scores, reverse=True)
    assert api.get("/api/tenders?sort=price").status_code == 422
    strong = api.get(f"/api/tenders/{STRONG}").json()
    assert strong["title_en"].startswith("Services to develop AI")


def test_a_run_shows_the_money_rules_it_used(api):
    run = api.get(f"/api/assessments/{api.get('/api/assessments').json()[0]['id']}").json()
    assert run["policy"]["min_margin_pct"] > 0 and run["published"] and run["law"] in ("2019", "2026")
