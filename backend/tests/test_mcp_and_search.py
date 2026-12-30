"""The MCP server, the search and the prediction model."""

import pytest

from app.agent import tool_definitions
from app.documents import tender_details
from app.mcp import client as mcp_client
from app.mcp import tools
from app.mcp.tool_inputs import RoleMonths
from app.prediction import win_model
from app.rag import rulebook

TOOL_NAMES = [
    "read_tender",
    "note_requirements",
    "search_rules",
    "check_certificates",
    "check_team",
    "check_projects",
    "find_partner",
    "calculate_profit",
    "compare_ways_to_deliver",
    "predict_win_chance",
]


def test_the_server_offers_every_tool():
    offered = mcp_client.list_tools()
    assert [tool["name"] for tool in offered] == TOOL_NAMES
    assert all(tool["description"] for tool in offered)


def test_a_call_goes_through_mcp():
    check_result = mcp_client.call_tool(
        "check_certificates", {"requirement_id": "M2", "certificates": ["ISO 27001"]}, "T-101"
    )
    assert check_result["met"] is True


@pytest.mark.parametrize(
    "name, arguments, expected_message",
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
        ("send_email", {}, "There is no tool called send_email"),
    ],
)
def test_a_wrong_call_gets_a_clear_sentence(name, arguments, expected_message):
    with pytest.raises(mcp_client.ToolCallError, match=expected_message):
        mcp_client.call_tool(name, arguments, "T-101")


def test_a_server_that_is_off_gives_a_clear_message(monkeypatch):
    monkeypatch.setattr(mcp_client, "get_server_address", lambda: "http://localhost:9/mcp")
    with pytest.raises(mcp_client.McpServerDown, match="does not answer"):
        mcp_client.list_tools()


def test_the_model_never_chooses_the_tender():
    for definition in tool_definitions.get_tool_definitions():
        assert "tender_id" not in definition["parameters"]["properties"]
        assert definition["parameters"]["required"][0] == "why"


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
    assert rule in [found_rule["id"] for found_rule in rulebook.search_rulebook(question)]


def test_the_prediction_makes_sense():
    model = win_model.get_trained_model()
    assert model.number_of_bids == 600 and model.score_on_unseen_bids > 0.7
    with_no_projects = win_model.predict_win_chance("AI", 3_000_000, 0, 20, False)
    with_four_projects = win_model.predict_win_chance("AI", 3_000_000, 4, 20, False)
    assert with_no_projects["win_chance_pct"] < with_four_projects["win_chance_pct"]


def test_the_agent_can_only_note_words_that_are_in_the_document():
    with pytest.raises(ValueError, match="not in the document"):
        tools.note_requirements("T-201", ["The bidder must have won ten prizes for cloud work."])
    real_words = "act as the billing and commercial intermediary between SWPC and the cloud service providers"
    assert tools.note_requirements("T-201", [real_words])["requirements"] == [
        {"id": "M1", "text": real_words, "page": 3}
    ]
    other_words = "fully hosted within the Kingdom of Saudi Arabia"
    assert (
        tools.note_requirements("T-201", [other_words])["requirements"][0]["text"] == real_words
    )  # the first list stays
    assert tools.read_tender("T-201")["requirements"][0]["text"] == real_words  # the next analysis can read them


def test_our_own_price_when_the_tender_gives_none():
    team = [RoleMonths(role="Cloud Engineer", people=1, months=3)]
    cost = tools.calculate_profit("T-201", team, 0, 0, "")
    assert cost["our_price"] and cost["margin_pct"] == 20
    with pytest.raises(ValueError, match="not in the document"):
        tools.calculate_profit("T-201", team, 987_654, 0, "")
    with pytest.raises(ValueError, match="gives a contract value"):
        tools.calculate_profit("T-101", team, 0, 0, "")


def test_a_card_keeps_only_what_the_document_says():
    text = "Tender for a Data Platform by the Harbour Office. Closing 5 March 2026."
    tender_card = {
        "title": "Data Platform",
        "agency": "Another Office",
        "closing": "2026-03-05",
        "issued": "2025-01-09",
        "field": "Data",
    }
    assert tender_details.keep_confirmed_details(tender_card, text) == {
        "title": "Data Platform",
        "closing": "2026-03-05",
        "field": "Data",
    }
