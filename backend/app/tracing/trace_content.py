"""What we show in Langfuse for each step.

These functions only arrange facts that the run already has, so a person can read them quickly.
They change nothing in the run. "notebook" is the agent's notebook (see agent/notebook.py).
"""

DECISION_NAMES = {"approve": "approved", "reject": "rejected", "look_again": "wants further investigation"}

# The checks in words, for the Langfuse record
WHAT_THE_GUARDRAILS_CHECK = [
    "The tender was read and the rulebook was searched.",
    "Every requirement is answered once, and each answer agrees with the tool results.",
    "A partner only covers what the tools confirmed.",
    "Every quote is word for word in a rule that the search found.",
    "The calculation exists and uses the same partner.",
    "The decision follows from the requirements, the margin and the ways to deliver.",
]


def tender_card(tender: dict) -> dict:
    fields = ("id", "title", "agency", "reference", "field", "issued", "closing", "value", "months")
    return {field: tender.get(field) for field in fields}


def run_input(state: dict, tender: dict) -> dict:
    """Step 01: what the person asked, and about which tender."""
    return {
        "user_request": state["items"][0]["content"],
        "tender": tender_card(tender),
        "requirements_in_the_document": state["case"]["requirements"],
        "document": tender["file"] | {"characters": len(tender["document"])},
    }


def describe_tool_calls(tool_calls: list[dict]) -> str:
    """A short name for what the agent does next.

    >>> describe_tool_calls([{"name": "read_tender"}])
    'read_tender'
    >>> describe_tool_calls([{"name": "check_team"}, {"name": "check_projects"}])
    '2 tool calls'
    """
    if not tool_calls:
        return "no tool call"
    if len(tool_calls) == 1:
        return tool_calls[0]["name"]
    return f"{len(tool_calls)} tool calls"


def last_answer_was_refused(conversation: list[dict]) -> bool:
    """Did the last answer come back from the guardrails?"""
    last_item = conversation[-1]
    return last_item.get("type") == "function_call_output" and '"accepted": false' in last_item["output"]


def answer_and_evidence(requirements: list[dict], notebook: dict, answer: dict) -> dict:
    """The answer next to what the tools found: this is what the guardrails compare."""
    calculation = notebook["costs"].get(answer["cost_id"]) or {}
    return {
        "decision": answer["decision"],
        "summary": answer["summary"],
        "requirements": _requirement_lines(requirements, answer["requirements"], notebook),
        "quotes": {quote["rule_id"]: quote["quote"] for quote in answer["quotes"]},
        "rules_the_search_found": sorted(set(notebook["rules"])),
        "calculation": answer["cost_id"],
        "margin_pct": calculation.get("margin_pct"),
        "minimum_margin_pct": calculation.get("minimum_margin_pct"),
        "partner_id": answer["partner_id"],
    }


def sources_of_recommendation(result: dict, notebook: dict) -> dict:
    """Where every part of the final recommendation comes from."""
    citations = {}
    for quote in result["quotes"]:
        found_with = _how_the_rule_was_found(quote["rule_id"], notebook)
        citations[f"{quote['rule_id']} {quote['title']}"] = f"“{quote['quote']}” ({found_with})"
    return {
        "requirements": _requirement_lines(result["needs"], result["requirements"], notebook),
        "citations": citations,
        "calculation": result["cost"],
        "win_chance": result["win_chance"],
        "partner": result["partner"],
    }


def recommendation(result: dict) -> dict:
    """The final recommendation in a few fields."""
    calculation = result["cost"] or {}
    win_chance = result["win_chance"] or {}
    partner = result["partner"] or {}
    return {
        "decision": result["decision"],
        "summary": result["summary"],
        "margin_pct": calculation.get("margin_pct"),
        "win_chance_pct": win_chance.get("win_chance_pct"),
        "partner": partner.get("name"),
        "risks": result["risks"],
        "questions": result["questions"],
        "next_steps": result["next_steps"],
    }


def _requirement_lines(requirements: list[dict], answers: list[dict], notebook: dict) -> dict:
    """One line for each requirement.

    Example: {"M1": "MET ← check_certificates passed | A valid Commercial Registration."}
    """
    status_by_id = {answer["id"]: answer["status"] for answer in answers}
    lines = {}
    for requirement in requirements:
        requirement_id = requirement["id"]

        evidence = []
        for check in notebook["checks"].get(requirement_id, []):
            outcome = "passed" if check["ok"] else f"failed: {check['detail']}"
            evidence.append(f"{check['tool']} {outcome}")
        for partner_id, covered_requirements in notebook["partners"].items():
            if requirement_id in covered_requirements:
                evidence.append(f"partner {partner_id} may cover it")

        status = status_by_id.get(requirement_id, "no answer").upper()
        because = "; ".join(evidence) or "no tool checked this"
        lines[requirement_id] = f"{status} ← {because} | {requirement['text']}"
    return lines


def _how_the_rule_was_found(rule_id: str, notebook: dict) -> str:
    for entry in notebook["log"]:
        if entry["tool"] != "search_rules":
            continue
        found_ids = [rule["rule_id"] for rule in entry["result"]["rules"]]
        if rule_id in found_ids:
            return f"found with: {entry['args'].get('query')}"
    return "named by find_partner"
