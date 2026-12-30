"""What we show in Langfuse for each step.

These functions only arrange facts that the evaluation already has, so a person can read them quickly.
They change nothing in the evaluation. trace_steps.py uses them. "tool_evidence" is what the tools found (see agent/tool_evidence.py).
"""

DECISION_DESCRIPTIONS = {"approve": "approved", "reject": "rejected", "look_again": "wants further investigation"}

# The checks in words, for the Langfuse record
WHAT_THE_GUARDRAILS_CHECK = [
    "The tender was read and the rulebook was searched.",
    "Every requirement is answered once, and each answer agrees with the tool results.",
    "A partner only covers what the tools confirmed.",
    "Every quote is word for word in a rule that the search found.",
    "The calculation exists and uses the same partner.",
    "The decision follows from the requirements, the margin and the ways to deliver.",
]


def summarize_tender(tender: dict) -> dict:
    """The details of a tender without its long text."""
    summary = {}
    for field in ("id", "title", "agency", "reference", "field", "issued", "closing", "value", "months"):
        summary[field] = tender.get(field)
    return summary


def describe_first_input(initial_state: dict, tender: dict) -> dict:
    """Step 01: what the person asked, and about which tender."""
    return {
        "user_request": initial_state["conversation_history"][0]["content"],
        "tender": summarize_tender(tender),
        "requirements_in_the_document": initial_state["tender_and_company_context"]["requirements"],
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


def was_last_answer_refused(conversation_history: list[dict]) -> bool:
    """Did the last answer come back from the guardrails?"""
    last_item = conversation_history[-1]
    return last_item.get("type") == "function_call_output" and '"accepted": false' in last_item["output"]


def compare_answer_with_evidence(requirements: list[dict], tool_evidence: dict, submitted_answer: dict) -> dict:
    """The answer next to what the tools found: this is what the guardrails compare."""
    calculation = tool_evidence["calculations"].get(submitted_answer["cost_id"]) or {}
    quotes_by_rule = {}
    for quote in submitted_answer["quotes"]:
        quotes_by_rule[quote["rule_id"]] = quote["quote"]
    return {
        "decision": submitted_answer["decision"],
        "summary": submitted_answer["summary"],
        "requirements": _describe_requirements(requirements, submitted_answer["requirements"], tool_evidence),
        "quotes": quotes_by_rule,
        "rules_the_search_found": sorted(set(tool_evidence["found_rule_ids"])),
        "calculation": submitted_answer["cost_id"],
        "margin_pct": calculation.get("margin_pct"),
        "minimum_margin_pct": calculation.get("minimum_margin_pct"),
        "partner_id": submitted_answer["partner_id"],
    }


def list_sources_of_recommendation(final_recommendation: dict, tool_evidence: dict) -> dict:
    """Where every part of the final recommendation comes from."""
    citations = {}
    for quote in final_recommendation["quotes"]:
        found_with = _how_the_rule_was_found(quote["rule_id"], tool_evidence)
        citations[f"{quote['rule_id']} {quote['title']}"] = f"“{quote['quote']}” ({found_with})"
    return {
        "requirements": _describe_requirements(
            final_recommendation["needs"], final_recommendation["requirements"], tool_evidence
        ),
        "citations": citations,
        "calculation": final_recommendation["cost"],
        "win_chance": final_recommendation["win_chance"],
        "partner": final_recommendation["partner"],
    }


def summarize_recommendation(final_recommendation: dict) -> dict:
    """The final recommendation in a few fields."""
    calculation = final_recommendation["cost"] or {}
    win_chance = final_recommendation["win_chance"] or {}
    partner = final_recommendation["partner"] or {}
    return {
        "decision": final_recommendation["decision"],
        "summary": final_recommendation["summary"],
        "margin_pct": calculation.get("margin_pct"),
        "win_chance_pct": win_chance.get("win_chance_pct"),
        "partner": partner.get("name"),
        "risks": final_recommendation["risks"],
        "questions": final_recommendation["questions"],
        "next_steps": final_recommendation["next_steps"],
    }


def _describe_requirements(requirements: list[dict], answers: list[dict], tool_evidence: dict) -> dict:
    """One line for each requirement.

    Example: {"M1": "MET ← check_certificates passed | A valid Commercial Registration."}
    """
    status_by_id = {}
    for answer in answers:
        status_by_id[answer["id"]] = answer["status"]

    requirement_descriptions = {}
    for requirement in requirements:
        requirement_id = requirement["id"]

        # Step 1: Collect what the tools found about this requirement
        evidence = []
        for check in tool_evidence["requirement_checks"].get(requirement_id, []):
            outcome = "passed"
            if not check["passed"]:
                outcome = f"failed: {check['failure_reason']}"
            evidence.append(f"{check['tool_name']} {outcome}")
        for partner_id, covered_requirements in tool_evidence["requirements_covered_by_partner"].items():
            if requirement_id in covered_requirements:
                evidence.append(f"partner {partner_id} may cover it")

        # Step 2: Write it in one line, next to the status in the answer
        status = status_by_id.get(requirement_id, "no answer").upper()
        evidence_text = "; ".join(evidence) or "no tool checked this"
        requirement_descriptions[requirement_id] = f"{status} ← {evidence_text} | {requirement['text']}"
    return requirement_descriptions


def _how_the_rule_was_found(rule_id: str, tool_evidence: dict) -> str:
    """The search question that found this rule."""
    for tool_call in tool_evidence["finished_tool_calls"]:
        if tool_call["tool_name"] != "search_rules":
            continue
        found_ids = [rule["rule_id"] for rule in tool_call["result"]["rules"]]
        if rule_id in found_ids:
            return f"found with: {tool_call['arguments'].get('query')}"
    return "named by find_partner"
