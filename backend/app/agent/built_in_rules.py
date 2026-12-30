"""Simple written rules that replace the AI model when there is no OpenAI key.

The rules look at what the tools found so far and pick the next step:

    1. read the tender             4. look for a partner if something is missing
    2. search the rules            5. calculate the profit and the chance to win
    3. check each requirement      6. hand in the answer

They only understand simple sentences, like the ones in our mock documents.
A requirement they can't read becomes "unclear". They never guess.

"log" in this file is the list of finished tool calls from the notebook:
    [{"tool": "check_team", "args": {...}, "result": {...}}, ...]
"""

import json
import re
import secrets
from typing import NamedTuple

from ..config import settings
from ..documents import tender_details
from ..rag import rulebook
from .answer import SUBMIT_ANSWER
from .guardrails import is_small_price_rise


class PlannedCall(NamedTuple):
    """One tool that we want to call."""

    tool: str
    why: str  # a sentence for the person who is watching
    arguments: dict


def choose_tool_calls(case: dict, notebook: dict, question: str) -> list[dict]:
    """The next tool calls, in the same format that OpenAI uses."""
    tool_calls = []
    for planned in _plan(case, notebook["log"], question):
        tool_calls.append(
            {
                "type": "function_call",
                "call_id": f"offline_{secrets.token_hex(6)}",
                "name": planned.tool,
                "arguments": json.dumps({"why": planned.why, **planned.arguments}),
            }
        )
    return tool_calls


# ---- Choosing the next step ----------------------------------------------------


def _plan(case: dict, log: list[dict], question: str) -> list[PlannedCall]:
    """Go through the steps in order, and return the first one that is not done yet."""
    # Step 1: Read the tender
    if not log:
        return [PlannedCall("read_tender", "First I read the full document.", {})]
    if question:
        return _look_again(log, question)

    # Step 2: Search the rules
    if not _entries(log, "search_rules"):
        query = "Which papers and requirements must every bidder have?"
        return [PlannedCall("search_rules", "I look for the rules that apply.", {"query": query})]

    # Step 3: Check every requirement, all at once
    checks = _plan_checks(case)
    checks_are_done = any("requirement_id" in entry["args"] for entry in log)
    if checks and not checks_are_done:
        return checks

    # Step 4: Look for a partner for everything that failed
    failed = _failed_checks(log)
    if failed and not _entries(log, "find_partner"):
        return [_plan_partner_search(requirement_id, entry) for requirement_id, entry in failed.items()]
    partner_id = _best_partner(log, failed)
    gap_is_open = bool(failed) and not partner_id

    # Step 5: Calculate the money, if the document says enough
    budget = _read_budget(case, partner_id)
    everything_is_clear = bool(case["requirements"]) and not _unclear_requirements(case)
    if budget and everything_is_clear and not gap_is_open:
        money_step = _plan_money_step(log, budget, partner_id)
        if money_step:
            return [money_step]
    elif not gap_is_open and len(_entries(log, "search_rules")) < 2:
        query = "How can a bidder ask about unclear or missing information?"
        return [
            PlannedCall("search_rules", "Details are missing. I check how we can ask the agency.", {"query": query})
        ]

    # Step 6: Hand in the answer
    answer = _write_answer(case, log, failed, partner_id)
    return [PlannedCall(SUBMIT_ANSWER, "I have what I need. I write the answer.", answer)]


def _look_again(log: list[dict], question: str) -> list[PlannedCall]:
    """The person asked a question. Search the rules for it, and compare the ways to deliver."""
    steps = [PlannedCall("search_rules", "I look into your question.", {"query": question})]
    calculations = _entries(log, "calculate_profit")
    if calculations:
        same_arguments = calculations[-1]["args"]
        steps.append(PlannedCall("compare_ways_to_deliver", "I look for a better way to do the work.", same_arguments))
    return steps


def _plan_checks(case: dict) -> list[PlannedCall]:
    checks = []
    for requirement in case["requirements"]:
        check = _plan_check(case, requirement)
        if check:
            checks.append(check)
    return checks


def _plan_check(case: dict, requirement: dict) -> PlannedCall | None:
    """Pick the tool that can check one requirement. None means: we don't understand the sentence."""
    requirement_id = requirement["id"]
    text = requirement["text"]

    # "At least 2 completed projects in cloud."
    projects = re.search(r"(\d+) completed projects? in (.+?)\.?$", text)
    if projects:
        arguments = {"requirement_id": requirement_id, "field": projects[2], "projects_needed": int(projects[1])}
        return PlannedCall("check_projects", "I look for similar projects we finished.", arguments)

    # "3 AI Engineers must be available."
    people = _read_people(text)
    if "available" in text and people:
        arguments = {"requirement_id": requirement_id, "people": people}
        return PlannedCall("check_team", "I check if enough people are free.", arguments)

    # "A valid ISO 27001 certificate."
    certificates = [name for name in case["known_certificates"] if name.lower() in text.lower()]
    if certificates:
        arguments = {"requirement_id": requirement_id, "certificates": certificates}
        return PlannedCall("check_certificates", "I check our certificates.", arguments)
    return None


def _plan_partner_search(requirement_id: str, failed_entry: dict) -> PlannedCall:
    certificates = failed_entry["result"].get("certificates", [])
    missing_certificates = [row["certificate"] for row in certificates if not row["valid"]]
    arguments = {
        "requirement_id": requirement_id,
        "certificates": missing_certificates,
        "people": failed_entry["args"].get("people", []),
    }
    return PlannedCall("find_partner", f"We don't meet {requirement_id}. I look for a partner.", arguments)


def _plan_money_step(log: list[dict], budget: dict, partner_id: str) -> PlannedCall | None:
    """First the profit, then other ways to deliver if the profit is too low, then the chance to win."""
    calculations = _entries(log, "calculate_profit")
    if not calculations:
        return PlannedCall("calculate_profit", "Now I check if this work makes enough profit.", budget)

    profit_is_good = calculations[0]["result"]["good_enough"]
    if not profit_is_good and not _entries(log, "compare_ways_to_deliver"):
        return PlannedCall("compare_ways_to_deliver", "The profit is too low. I try other ways to do the work.", budget)

    if not _entries(log, "predict_win_chance"):
        arguments = {
            "contract_value": budget["contract_value"],
            "margin_pct": _best_calculation(log)["margin_pct"],
            "with_partner": bool(partner_id),
        }
        return PlannedCall("predict_win_chance", "I ask the prediction model how likely we are to win.", arguments)
    return None


# ---- Reading the document --------------------------------------------------------


def _read_people(text: str) -> list[dict]:
    """
    >>> _read_people("1 Project Manager and 3 AI Engineers")
    [{'role': 'Project Manager', 'people': 1}, {'role': 'AI Engineer', 'people': 3}]
    """
    people = []
    for number, role in re.findall(r"(\d+) ([A-Z]\w+(?: [A-Z]\w+)*)", text):
        people.append({"role": role.removesuffix("s"), "people": int(number)})
    return people


def _read_budget(case: dict, partner_id: str) -> dict | None:
    """The arguments for calculate_profit, or None if the document does not say enough."""
    terms = tender_details.find_contract_terms(case["document"])
    if not terms["value"] or not terms["months"] or not terms["team"]:
        return None

    free_people = case["free_people"]
    team = []
    for need in _read_people(terms["team"]):
        role = need["role"]
        people = need["people"]
        if partner_id:  # the partner supplies the people that we don't have
            people = min(people, free_people.get(role, 0))
        if people == 0:
            continue
        if role not in free_people:
            return None  # we have no such job, so we can't know its cost
        team.append({"role": role, "people": people, "months": terms["months"]})
    return {
        "contract_value": terms["value"],
        "team": team,
        "other_costs": terms["other_costs"],
        "partner_id": partner_id,
    }


def _unclear_requirements(case: dict) -> list[str]:
    """The ids of the requirements that these rules can't read."""
    unclear = []
    for requirement in case["requirements"]:
        if not _plan_check(case, requirement):
            unclear.append(requirement["id"])
    return unclear


# ---- Reading the notebook -----------------------------------------------------------


def _entries(log: list[dict], tool: str) -> list[dict]:
    """The finished calls of one tool."""
    return [entry for entry in log if entry["tool"] == tool]


def _failed_checks(log: list[dict]) -> dict[str, dict]:
    """The checks that we did not pass, by requirement: {"M2": the log entry}"""
    failed = {}
    for entry in log:
        if entry["result"].get("met") is False:
            failed[entry["args"]["requirement_id"]] = entry
    return failed


def _best_partner(log: list[dict], failed: dict) -> str:
    """The first partner that may cover every gap, or "" if there is none."""
    searches = _entries(log, "find_partner")
    if not failed or not searches:
        return ""
    partners_for_each_gap = []
    for entry in searches:
        usable = {partner["partner_id"] for partner in entry["result"]["partners"] if partner["usable"]}
        partners_for_each_gap.append(usable)
    covers_everything = set.intersection(*partners_for_each_gap)
    return min(covers_everything, default="")


def _best_calculation(log: list[dict]) -> dict:
    """The standard team if it earns enough. If not, the way with the best margin."""
    standard = _entries(log, "calculate_profit")[0]["result"]
    if standard["good_enough"]:
        return standard
    best = None
    for entry in _entries(log, "compare_ways_to_deliver"):
        for calculation in entry["result"]["ways"]:
            if best is None or calculation["margin_pct"] > best["margin_pct"]:
                best = calculation
    return best or standard


# ---- Writing the answer ----------------------------------------------------------------


def _write_answer(case: dict, log: list[dict], failed: dict, partner_id: str) -> dict:
    """The input of submit_answer (see answer.py)."""
    if failed and not partner_id:
        decision = _say_no(failed)
    elif not _entries(log, "calculate_profit"):
        decision = _ask_first(case)
    else:
        decision = _judge_profit(case, log, partner_id)

    unclear = _unclear_requirements(case)
    requirements = []
    for requirement in case["requirements"]:
        requirement_id = requirement["id"]
        if requirement_id in unclear:
            status = "unclear"
        elif requirement_id not in failed:
            status = "met"
        elif partner_id:
            status = "met_by_partner"
        else:
            status = "not_met"
        requirements.append({"id": requirement_id, "status": status})

    answer = {
        "requirements": requirements,
        "quotes": [_choose_quote(log, decision["decision"])],
        "partner_id": partner_id,
        "cost_id": "",
        "questions": [],
    }
    return answer | decision


def _say_no(failed: dict) -> dict:
    return {
        "decision": "no_bid",
        "summary": f"We don't meet {' and '.join(failed)}, and it is mandatory. No partner may cover it. The agency would exclude our offer.",
        "risks": ["Weeks of work on an offer that would be excluded."],
        "next_steps": ["Use the time for another tender.", "Decide if this ability is worth building for later."],
    }


def _ask_first(case: dict) -> dict:
    questions = [f"Can you explain requirement {requirement_id}?" for requirement_id in _unclear_requirements(case)]
    if not case["requirements"]:
        questions.append("Which requirements are mandatory?")
    if not _read_budget(case, partner_id=""):
        questions += ["What is the contract value?", "How long is the contract?", "Which team do you expect?"]
    return {
        "decision": "ask_first",
        "questions": questions,
        "summary": "The document does not say enough. We can't check our ability or the cost yet.",
        "risks": ["We could price the wrong work."],
        "next_steps": ["Send the questions to the agency.", "Start the agent again when you have the answers."],
    }


def _judge_profit(case: dict, log: list[dict], partner_id: str) -> dict:
    calculation = _best_calculation(log)
    margins = (
        f"The expected margin is {calculation['margin_pct']}%, and our minimum is {calculation['minimum_margin_pct']}%."
    )

    if calculation["good_enough"] and partner_id:
        return {
            "decision": "bid_with_partner",
            "cost_id": calculation["cost_id"],
            "summary": f"{case['partner_names'].get(partner_id, '')} covers what we lack. {margins}",
            "risks": ["The agency must agree to the partner in writing."],
            "next_steps": ["Agree terms with the partner.", "Reserve the team.", "Prepare the offer."],
        }
    if calculation["good_enough"]:
        return {
            "decision": "bid",
            "cost_id": calculation["cost_id"],
            "summary": f"We meet every requirement. {margins}",
            "risks": ["The costs are estimates."],
            "next_steps": ["Reserve the team.", "Prepare the offer."],
        }
    if is_small_price_rise(calculation):
        price = calculation["lowest_good_price"]
        return {
            "decision": "raise_price",
            "cost_id": calculation["cost_id"],
            "summary": f"We have the skills, but the profit is too low. {margins} The price must be at least SAR {price:,}.",
            "risks": ["A higher price may lose the tender."],
            "next_steps": ["Review the price with sales.", "Prepare the offer with the new price."],
        }
    return {
        "decision": "no_bid",
        "cost_id": calculation["cost_id"],
        "summary": f"No way of doing this work makes enough profit. {margins}",
        "risks": ["We would lose money."],
        "next_steps": ["Use the time for another tender."],
    }


def _choose_quote(log: list[dict], decision: str) -> dict:
    """Copy the text of a rule that fits the decision. We copy real words and never write them."""
    if decision == "bid_with_partner":
        rule_id = settings().partner_rule
        return {"rule_id": rule_id, "quote": rulebook.load_rules()[rule_id]["text"]}

    word_for_decision = {"no_bid": "excluded", "ask_first": "questions"}
    wanted_word = word_for_decision.get(decision, "Commercial Registration")
    found_rules = []
    for entry in _entries(log, "search_rules"):
        found_rules += entry["result"]["rules"]
    for rule in found_rules:
        if wanted_word in rule["text"]:
            return {"rule_id": rule["rule_id"], "quote": rule["text"]}
    return {"rule_id": found_rules[0]["rule_id"], "quote": found_rules[0]["text"]}
