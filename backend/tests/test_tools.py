"""The MCP server, the search and the prediction model."""

import pytest

from app import brains, mcp_client, predict, rag, tools


def test_the_server_offers_every_tool():
    offered = mcp_client.tools()
    assert [t["name"] for t in offered] == [t.__name__ for t in tools.ALL]
    assert all(t["description"] for t in offered)


def test_a_call_goes_through_mcp():
    found = mcp_client.call("check_certificates", {"requirement_id": "M2", "certificates": ["ISO 27001"]}, "T-101")
    assert found["met"] is True


@pytest.mark.parametrize("name, args, message", [
    ("check_team", {"requirement_id": "M99", "people": [{"role": "AI Engineer", "people": 1}]}, "There is no requirement M99"),
    ("calculate_profit", {"team": [{"role": "Astronaut", "people": 1, "months": 1}], "contract_value": 100, "other_costs": 0, "partner_id": ""}, "no Astronaut")])
def test_a_wrong_call_gets_a_clear_sentence(name, args, message):
    with pytest.raises(mcp_client.ToolProblem, match=message):
        mcp_client.call(name, args, "T-101")


def test_a_server_that_is_off_gives_a_clear_message(monkeypatch):
    monkeypatch.setattr(mcp_client, "address", lambda: "http://localhost:9/mcp")
    with pytest.raises(mcp_client.ServerDown, match="does not answer"):
        mcp_client.tools()


def test_the_model_never_chooses_the_tender():
    for spec in brains.specs():
        assert "tender_id" not in spec["parameters"]["properties"]
        assert spec["parameters"]["required"][0] == "why"


@pytest.mark.parametrize("question, rule", [
    ("How much of the work can a partner do?", "RULE-3"), ("كم يمكن أن تكون حصة الشريك؟", "RULE-3"),
    ("Which papers must every bidder have?", "RULE-1"), ("How can a bidder ask a question?", "RULE-5")])
def test_search_finds_the_right_rule(question, rule):
    assert rule in [r["id"] for r in rag.search(question)]


def test_the_prediction_makes_sense():
    _, score, bids = predict.model()
    assert bids == 600 and score > 0.7
    few, many = (predict.win_chance("AI", 3e6, n, 20, False)["win_chance_pct"] for n in (0, 4))
    assert few < many
