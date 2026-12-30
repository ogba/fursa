"""The MCP server, the search and the prediction model."""

import pytest

from app.agent import brains
from app.documents import reader
from app.mcp import client as mcp_client
from app.mcp import tools
from app.prediction import win_model
from app.rag import rulebook


def test_the_server_offers_every_tool():
    offered = mcp_client.tools()
    assert [t["name"] for t in offered] == [t.__name__ for t in tools.ALL]
    assert all(t["description"] for t in offered)


def test_a_call_goes_through_mcp():
    found = mcp_client.call("check_certificates", {"requirement_id": "M2", "certificates": ["ISO 27001"]}, "T-101")
    assert found["met"] is True


@pytest.mark.parametrize(
    "name, args, message",
    [
        (
            "check_team",
            {"requirement_id": "M99", "people": [{"role": "AI Engineer", "people": 1}]},
            "There is no requirement M99",
        ),
        (
            "calculate_profit",
            {
                "team": [{"role": "Astronaut", "people": 1, "months": 1}],
                "contract_value": 100,
                "other_costs": 0,
                "partner_id": "",
            },
            "no Astronaut",
        ),
    ],
)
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


@pytest.mark.parametrize(
    "question, rule",
    [
        ("How much of the work can a partner do?", "RULE-3"),
        ("كم يمكن أن تكون حصة الشريك؟", "RULE-3"),
        ("Which papers must every bidder have?", "RULE-1"),
        ("How can a bidder ask a question?", "RULE-5"),
    ],
)
def test_search_finds_the_right_rule(question, rule):
    assert rule in [r["id"] for r in rulebook.search(question)]


def test_the_prediction_makes_sense():
    _, score, bids = win_model.model()
    assert bids == 600 and score > 0.7
    few, many = (win_model.win_chance("AI", 3e6, n, 20, False)["win_chance_pct"] for n in (0, 4))
    assert few < many


def test_the_agent_can_only_note_words_that_are_in_the_document():
    with pytest.raises(ValueError, match="not in the document"):
        tools.note_requirements("T-201", ["The bidder must have won ten prizes for cloud work."])
    real = "act as the billing and commercial intermediary between SWPC and the cloud service providers"
    assert tools.note_requirements("T-201", [real])["requirements"] == [{"id": "M1", "text": real, "page": 3}]
    other = "fully hosted within the Kingdom of Saudi Arabia"
    assert tools.note_requirements("T-201", [other])["requirements"][0]["text"] == real  # the first list stays
    assert tools.read_tender("T-201")["requirements"][0]["text"] == real  # the next analysis can read them


def test_our_own_price_when_the_tender_gives_none():
    team = [tools.RoleMonths(role="Cloud Engineer", people=1, months=3)]
    cost = tools.calculate_profit("T-201", team, 0, 0, "")
    assert cost["our_price"] and cost["margin_pct"] == 20
    with pytest.raises(ValueError, match="not in the document"):
        tools.calculate_profit("T-201", team, 987_654, 0, "")
    with pytest.raises(ValueError, match="gives a contract value"):
        tools.calculate_profit("T-101", team, 0, 0, "")


def test_a_card_keeps_only_what_the_document_says():
    text = "Tender for a Data Platform by the Harbour Office. Closing 5 March 2026."
    card = {
        "title": "Data Platform",
        "agency": "Another Office",
        "closing": "2026-03-05",
        "issued": "2025-01-09",
        "field": "Data",
    }
    assert reader.confirmed(card, text) == {"title": "Data Platform", "closing": "2026-03-05", "field": "Data"}
