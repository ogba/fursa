"""What we show in Langfuse for each step. It only arranges facts that the run already has."""

DECISIONS = {"approve": "approved", "reject": "rejected", "look_again": "wants further investigation"}


def tender_card(tender: dict) -> dict:
    wanted = ("id", "title", "agency", "reference", "field", "issued", "closing", "value", "months")
    return {k: tender.get(k) for k in wanted}


def the_input(state: dict, tender: dict) -> dict:
    return {
        "user_request": state["items"][0]["content"],
        "tender": tender_card(tender),
        "requirements_in_the_document": state["case"]["requirements"],
        "document": tender["file"] | {"characters": len(tender["document"])},
    }


def next_action(calls: list[dict]) -> str:
    names = [c["name"] for c in calls]
    return names[0] if len(names) == 1 else f"{len(names)} tool calls" if names else "no tool call"


def was_refused(items: list[dict]) -> bool:
    """Did the last answer come back from the checks?"""
    return items[-1].get("type") == "function_call_output" and '"accepted": false' in items[-1]["output"]


def _requirements(needs: list[dict], given: list[dict], book: dict) -> dict:
    """One line for each requirement: the answer, and what the tools found."""
    said, lines = {r["id"]: r["status"] for r in given}, {}
    for need in needs:
        number = need["id"]
        found = [
            f"{c['tool']} {'passed' if c['ok'] else 'failed: ' + c['detail']}" for c in book["checks"].get(number, [])
        ]
        found += [f"partner {p} may cover it" for p, covers in book["partners"].items() if number in covers]
        answer = said.get(number, "no answer")
        lines[number] = f"{answer.upper()} ← {'; '.join(found) or 'no tool checked this'} | {need['text']}"
    return lines


def claims(needs: list[dict], book: dict, given: dict) -> dict:
    """The answer next to the evidence: this is what the guardrail compares."""
    cost = book["costs"].get(given["cost_id"]) or {}
    return {
        "decision": given["decision"],
        "summary": given["summary"],
        "requirements": _requirements(needs, given["requirements"], book),
        "quotes": {q["rule_id"]: q["quote"] for q in given["quotes"]},
        "rules_the_search_found": sorted(set(book["rules"])),
        "calculation": given["cost_id"],
        "margin_pct": cost.get("margin_pct"),
        "minimum_margin_pct": cost.get("minimum_margin_pct"),
        "partner_id": given["partner_id"],
    }


def _found_with(rule_id: str, book: dict) -> str:
    for entry in book["log"]:
        if entry["tool"] == "search_rules" and rule_id in [r["rule_id"] for r in entry["result"]["rules"]]:
            return f"found with: {entry['args'].get('query')}"
    return "named by find_partner"


def evidence(result: dict, book: dict) -> dict:
    """Where every part of the recommendation comes from."""
    return {
        "requirements": _requirements(result["needs"], result["requirements"], book),
        "citations": {
            f"{q['rule_id']} {q['title']}": f"“{q['quote']}” ({_found_with(q['rule_id'], book)})"
            for q in result["quotes"]
        },
        "calculation": result["cost"],
        "win_chance": result["win_chance"],
        "partner": result["partner"],
    }


def recommendation(result: dict) -> dict:
    cost = result["cost"] or {}
    return {
        "decision": result["decision"],
        "summary": result["summary"],
        "margin_pct": cost.get("margin_pct"),
        "win_chance_pct": (result["win_chance"] or {}).get("win_chance_pct"),
        "partner": (result["partner"] or {}).get("name"),
        "risks": result["risks"],
        "questions": result["questions"],
        "next_steps": result["next_steps"],
    }
