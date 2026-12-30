"""Simple written rules that replace the AI model when there is no OpenAI key.

The rules look at what the tools found so far and pick the next step:

    1. read the tender             4. look for a partner if something is missing
    2. search the rules            5. calculate the profit and the chance to win
    3. check each requirement      6. hand in the answer

They only understand simple sentences, like the ones in our mock documents.
A requirement they can't read becomes "unclear". They never guess.
"""

import json
import re
import secrets

from ..config import settings
from ..documents import reader
from ..rag import rulebook


def next_step(case: dict, book: dict, question: str) -> list[dict]:
    """The next tool calls, in the same format that OpenAI uses."""
    return [
        {
            "type": "function_call",
            "call_id": f"offline_{secrets.token_hex(6)}",
            "name": tool,
            "arguments": json.dumps({"why": why, **args}),
        }
        for tool, why, args in choose(case, book["log"], question)
    ]


def results(log: list[dict], tool: str) -> list[dict]:
    return [entry for entry in log if entry["tool"] == tool]


def choose(case: dict, log: list[dict], question: str) -> list[tuple[str, str, dict]]:
    if not log:
        return [("read_tender", "First I read the full document.", {})]
    if question:
        return look_again(log, question)
    if not results(log, "search_rules"):
        return [
            (
                "search_rules",
                "I look for the rules that apply.",
                {"query": "Which papers and requirements must every bidder have?"},
            )
        ]

    checks = [step for need in case["requirements"] if (step := check_for(case, need))]
    if checks and not any("requirement_id" in entry["args"] for entry in log):
        return checks

    failed = failed_requirements(log)
    if failed and not results(log, "find_partner"):
        return [partner_search(number, entry) for number, entry in failed.items()]

    partner = best_partner(log, failed)
    budget = read_budget(case, partner)
    if budget and case["requirements"] and not unclear(case) and (partner or not failed):
        if not results(log, "calculate_profit"):
            return [("calculate_profit", "Now I check if this work makes enough profit.", budget)]
        if not results(log, "calculate_profit")[0]["result"]["good_enough"] and not results(
            log, "compare_ways_to_deliver"
        ):
            return [("compare_ways_to_deliver", "The profit is too low. I try other ways to do the work.", budget)]
        if not results(log, "predict_win_chance"):
            return [
                (
                    "predict_win_chance",
                    "I ask the prediction model how likely we are to win.",
                    {
                        "contract_value": budget["contract_value"],
                        "margin_pct": best_cost(log)["margin_pct"],
                        "with_partner": bool(partner),
                    },
                )
            ]
    elif not (failed and not partner) and len(results(log, "search_rules")) < 2:
        return [
            (
                "search_rules",
                "Details are missing. I check how we can ask the agency.",
                {"query": "How can a bidder ask about unclear or missing information?"},
            )
        ]
    return [("submit_answer", "I have what I need. I write the answer.", write_answer(case, log, failed, partner))]


# ---- Reading simple sentences ----------------------------------------------


def read_people(text: str) -> list[dict]:
    """'1 Project Manager and 3 AI Engineers' -> two jobs with a number each."""
    return [
        {"role": role.removesuffix("s"), "people": int(number)}
        for number, role in re.findall(r"(\d+) ([A-Z]\w+(?: [A-Z]\w+)*)", text)
    ]


def check_for(case: dict, need: dict) -> tuple[str, str, dict] | None:
    """Pick the tool that can check one requirement."""
    number, text = need["id"], need["text"]
    if projects := re.search(r"(\d+) completed projects? in (.+?)\.?$", text):
        return (
            "check_projects",
            "I look for similar projects we finished.",
            {"requirement_id": number, "field": projects[2], "projects_needed": int(projects[1])},
        )
    if "available" in text and read_people(text):
        return (
            "check_team",
            "I check if enough people are free.",
            {"requirement_id": number, "people": read_people(text)},
        )
    if named := [name for name in case["known_certificates"] if name.lower() in text.lower()]:
        return "check_certificates", "I check our certificates.", {"requirement_id": number, "certificates": named}
    return None


def read_budget(case: dict, partner: str) -> dict | None:
    terms = reader.contract(case["document"])
    if not (terms["value"] and terms["months"] and terms["team"]):
        return None

    team = []
    for need in read_people(terms["team"]):  # a partner supplies the people we don't have
        people = min(need["people"], case["free_people"].get(need["role"], 0)) if partner else need["people"]
        if people and need["role"] not in case["free_people"]:
            return None  # we have no such job, so we can't know its cost
        if people:
            team.append({"role": need["role"], "people": people, "months": terms["months"]})
    return {"contract_value": terms["value"], "team": team, "other_costs": terms["other_costs"], "partner_id": partner}


# ---- Choosing the next step ------------------------------------------------


def look_again(log: list[dict], question: str) -> list[tuple[str, str, dict]]:
    """You asked a question. Search the rules for it, and compare the ways to deliver."""
    steps = [("search_rules", "I look into your question.", {"query": question})]
    if money := results(log, "calculate_profit"):
        steps.append(("compare_ways_to_deliver", "I look for a better way to do the work.", money[-1]["args"]))
    return steps


def failed_requirements(log: list[dict]) -> dict[str, dict]:
    checks = [entry for entry in log if "met" in entry["result"]]
    return {entry["args"]["requirement_id"]: entry for entry in checks if not entry["result"]["met"]}


def partner_search(number: str, entry: dict) -> tuple[str, str, dict]:
    missing = [c["certificate"] for c in entry["result"].get("certificates", []) if not c["valid"]]
    return (
        "find_partner",
        f"We don't meet {number}. I look for a partner.",
        {"requirement_id": number, "certificates": missing, "people": entry["args"].get("people", [])},
    )


def best_partner(log: list[dict], failed: dict) -> str:
    """The first partner that may cover every gap, or nothing."""
    able = [
        {p["partner_id"] for p in entry["result"]["partners"] if p["usable"]} for entry in results(log, "find_partner")
    ]
    return min(set.intersection(*able), default="") if failed and able else ""


def unclear(case: dict) -> list[str]:
    return [need["id"] for need in case["requirements"] if not check_for(case, need)]


def best_cost(log: list[dict]) -> dict:
    """The standard team if it earns enough. If not, the way with the best margin."""
    first = results(log, "calculate_profit")[0]["result"]
    ways = [way for entry in results(log, "compare_ways_to_deliver") for way in entry["result"]["ways"]]
    return first if first["good_enough"] or not ways else max(ways, key=lambda way: way["margin_pct"])


# ---- The answer ------------------------------------------------------------


def write_answer(case: dict, log: list[dict], failed: dict, partner: str) -> dict:
    def status(number: str) -> str:
        if number in unclear(case):
            return "unclear"
        return "met" if number not in failed else "met_by_partner" if partner else "not_met"

    if failed and not partner:
        chosen = say_no(failed)
    elif not results(log, "calculate_profit"):
        chosen = ask_first(case)
    else:
        chosen = judge_profit(case, log, partner)
    return {
        "requirements": [{"id": n["id"], "status": status(n["id"])} for n in case["requirements"]],
        "quotes": [quote(log, chosen["decision"])],
        "partner_id": partner,
        "cost_id": "",
        "questions": [],
        **chosen,
    }


def say_no(failed: dict) -> dict:
    return {
        "decision": "no_bid",
        "summary": f"We don't meet {' and '.join(failed)}, and it is mandatory. No partner may cover it. The agency would exclude our offer.",
        "risks": ["Weeks of work on an offer that would be excluded."],
        "next_steps": ["Use the time for another tender.", "Decide if this ability is worth building for later."],
    }


def ask_first(case: dict) -> dict:
    questions = [f"Can you explain requirement {number}?" for number in unclear(case)]
    if not case["requirements"]:
        questions.append("Which requirements are mandatory?")
    if not read_budget(case, ""):
        questions += ["What is the contract value?", "How long is the contract?", "Which team do you expect?"]
    return {
        "decision": "ask_first",
        "questions": questions,
        "summary": "The document does not say enough. We can't check our ability or the cost yet.",
        "risks": ["We could price the wrong work."],
        "next_steps": ["Send the questions to the agency.", "Start the agent again when you have the answers."],
    }


def judge_profit(case: dict, log: list[dict], partner: str) -> dict:
    cost = best_cost(log)
    margins = f"The expected margin is {cost['margin_pct']}%, and our minimum is {cost['minimum_margin_pct']}%."
    if cost["good_enough"]:
        name = case["partner_names"].get(partner, "")
        return {
            "decision": "bid_with_partner" if partner else "bid",
            "cost_id": cost["cost_id"],
            "summary": (f"{name} covers what we lack. " if partner else "We meet every requirement. ") + margins,
            "risks": ["The agency must agree to the partner in writing."] if partner else ["The costs are estimates."],
            "next_steps": ["Agree terms with the partner."] * bool(partner)
            + ["Reserve the team.", "Prepare the offer."],
        }
    price = cost["lowest_good_price"]
    if price and price <= cost["contract_value"] * (1 + settings().max_price_rise_pct / 100):
        return {
            "decision": "raise_price",
            "cost_id": cost["cost_id"],
            "summary": f"We have the skills, but the profit is too low. {margins} The price must be at least SAR {price:,}.",
            "risks": ["A higher price may lose the tender."],
            "next_steps": ["Review the price with sales.", "Prepare the offer with the new price."],
        }
    return {
        "decision": "no_bid",
        "cost_id": cost["cost_id"],
        "summary": f"No way of doing this work makes enough profit. {margins}",
        "risks": ["We would lose money."],
        "next_steps": ["Use the time for another tender."],
    }


def quote(log: list[dict], decision: str) -> dict:
    """Copy real words from a rule. Never write them."""
    found = [rule for entry in results(log, "search_rules") for rule in entry["result"]["rules"]]
    if decision == "bid_with_partner":
        return {"rule_id": settings().partner_rule, "quote": rulebook.rules()[settings().partner_rule]["text"]}
    wanted = {"no_bid": "excluded", "ask_first": "questions"}.get(decision, "Commercial Registration")
    rule = next((r for r in found if wanted in r["text"]), found[0])
    return {"rule_id": rule["rule_id"], "quote": rule["text"]}
