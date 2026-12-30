"""Simple written rules that replace the AI model when there is no OpenAI key.

The rules look at what the tools found so far and pick the next step:

    1. read the tender             4. look for a partner if something is missing
    2. search the rules            5. calculate the profit and the chance to win
    3. check each requirement      6. hand in the answer

get_next_action() in graph.py uses choose_tool_calls(), the main function of this file.

The rules only understand simple sentences, like the ones in our mock documents.
A requirement they can't read becomes "unclear". They never guess.

"finished_tool_calls" in this file comes from the evidence:
    [{"tool_name": "check_team", "arguments": {...}, "result": {...}}, ...]
"""

import json
import re
import secrets

from ..config import settings
from ..documents import tender_details
from ..rag import rulebook
from .answer import SUBMIT_ANSWER_TOOL
from .guardrails import is_small_price_rise

# ---- Choosing the next step ----------------------------------------------------


def choose_tool_calls(tender_and_company_context: dict, tool_evidence: dict, investigation_request: str) -> list[dict]:
    """Go through the steps in order, and return the tool calls of the first step that is not done yet.

    get_next_action() in graph.py calls this in every turn. All inputs come from the agent's state.
    The result has the same format as an answer of OpenAI (see _create_tool_call).
    """
    finished_tool_calls = tool_evidence["finished_tool_calls"]

    # Step 1: Read the tender
    if not finished_tool_calls:
        return [_create_tool_call("read_tender", "First I read the full document.", {})]
    if investigation_request:
        return _plan_investigation(finished_tool_calls, investigation_request)

    # Step 2: Search the rules
    if not _find_calls_of_tool(finished_tool_calls, "search_rules"):
        query = "Which papers and requirements must every bidder have?"
        return [_create_tool_call("search_rules", "I look for the rules that apply.", {"query": query})]

    # Step 3: Check every requirement, all at once
    planned_checks = _plan_checks(tender_and_company_context)
    checks_are_done = False
    for tool_call in finished_tool_calls:
        if "requirement_id" in tool_call["arguments"]:
            checks_are_done = True
    if planned_checks and not checks_are_done:
        return planned_checks

    # Step 4: Look for a partner for everything that failed
    failed_checks = _find_failed_checks(finished_tool_calls)
    if failed_checks and not _find_calls_of_tool(finished_tool_calls, "find_partner"):
        partner_searches = []
        for requirement_id, failed_check in failed_checks.items():
            partner_searches.append(_plan_partner_search(requirement_id, failed_check))
        return partner_searches
    partner_id = _choose_partner(finished_tool_calls, failed_checks)
    everything_is_covered = not failed_checks or bool(partner_id)

    # Step 5: Calculate the money, if the document says enough
    calculation_input = _read_calculation_input(tender_and_company_context, partner_id)
    requirements = tender_and_company_context["requirements"]
    everything_is_clear = bool(requirements) and not _find_unclear_requirements(tender_and_company_context)
    if calculation_input and everything_is_clear and everything_is_covered:
        planned_money_call = _plan_money_call(finished_tool_calls, calculation_input, partner_id)
        if planned_money_call:
            return [planned_money_call]
    elif everything_is_covered and len(_find_calls_of_tool(finished_tool_calls, "search_rules")) < 2:
        query = "How can a bidder ask about unclear or missing information?"
        return [
            _create_tool_call(
                "search_rules", "Details are missing. I check how we can ask the agency.", {"query": query}
            )
        ]

    # Step 6: Hand in the answer
    answer = _write_answer(tender_and_company_context, finished_tool_calls, failed_checks, partner_id)
    return [_create_tool_call(SUBMIT_ANSWER_TOOL, "I have what I need. I write the answer.", answer)]


def _create_tool_call(tool_name: str, reason: str, arguments: dict) -> dict:
    """One tool call, in the same format that OpenAI uses. So the graph treats both the same.

    reason is a sentence for the person who is watching. call_id connects the call with its result later.
    """
    return {
        "type": "function_call",
        "call_id": f"offline_{secrets.token_hex(6)}",
        "name": tool_name,
        "arguments": json.dumps({"why": reason, **arguments}),
    }


def _plan_investigation(finished_tool_calls: list[dict], investigation_request: str) -> list[dict]:
    """The manager asked a question. Search the rules for it, and compare the ways to deliver."""
    planned_calls = [_create_tool_call("search_rules", "I look into your question.", {"query": investigation_request})]
    calculations = _find_calls_of_tool(finished_tool_calls, "calculate_profit")
    if calculations:
        same_arguments = calculations[-1]["arguments"]
        planned_calls.append(
            _create_tool_call("compare_ways_to_deliver", "I look for a better way to do the work.", same_arguments)
        )
    return planned_calls


def _plan_checks(tender_and_company_context: dict) -> list[dict]:
    """One tool call for each requirement that these rules can read."""
    planned_checks = []
    for requirement in tender_and_company_context["requirements"]:
        planned_check = _plan_check(tender_and_company_context, requirement)
        if planned_check:
            planned_checks.append(planned_check)
    return planned_checks


def _plan_check(tender_and_company_context: dict, requirement: dict) -> dict | None:
    """Pick the tool that can check one requirement. None means: we don't understand the sentence."""
    requirement_id = requirement["id"]
    text = requirement["text"]

    # "At least 2 completed projects in cloud."
    projects_match = re.search(r"(\d+) completed projects? in (.+?)\.?$", text)
    if projects_match:
        arguments = {
            "requirement_id": requirement_id,
            "field": projects_match[2],
            "projects_needed": int(projects_match[1]),
        }
        return _create_tool_call("check_projects", "I look for similar projects we finished.", arguments)

    # "3 AI Engineers must be available."
    people = _read_people(text)
    if "available" in text and people:
        arguments = {"requirement_id": requirement_id, "people": people}
        return _create_tool_call("check_team", "I check if enough people are free.", arguments)

    # "A valid ISO 27001 certificate."
    certificates = []
    for certificate_name in tender_and_company_context["known_certificates"]:
        if certificate_name.lower() in text.lower():
            certificates.append(certificate_name)
    if certificates:
        arguments = {"requirement_id": requirement_id, "certificates": certificates}
        return _create_tool_call("check_certificates", "I check our certificates.", arguments)
    return None


def _plan_partner_search(requirement_id: str, failed_check: dict) -> dict:
    """Look for a partner that has what we miss. failed_check is the finished tool call that failed."""
    missing_certificates = []
    for certificate_check in failed_check["result"].get("certificates", []):  # empty for a check of people
        if not certificate_check["valid"]:
            missing_certificates.append(certificate_check["certificate"])

    arguments = {
        "requirement_id": requirement_id,
        "certificates": missing_certificates,
        "people": failed_check["arguments"].get("people", []),
    }
    return _create_tool_call("find_partner", f"We don't meet {requirement_id}. I look for a partner.", arguments)


def _plan_money_call(finished_tool_calls: list[dict], calculation_input: dict, partner_id: str) -> dict | None:
    """First the profit, then other ways to deliver if the profit is too low, then the chance to win."""
    calculations = _find_calls_of_tool(finished_tool_calls, "calculate_profit")
    if not calculations:
        return _create_tool_call("calculate_profit", "Now I check if this work makes enough profit.", calculation_input)

    profit_is_good_enough = calculations[0]["result"]["good_enough"]
    if not profit_is_good_enough and not _find_calls_of_tool(finished_tool_calls, "compare_ways_to_deliver"):
        return _create_tool_call(
            "compare_ways_to_deliver", "The profit is too low. I try other ways to do the work.", calculation_input
        )

    if not _find_calls_of_tool(finished_tool_calls, "predict_win_chance"):
        arguments = {
            "contract_value": calculation_input["contract_value"],
            "margin_pct": _choose_best_calculation(finished_tool_calls)["margin_pct"],
            "with_partner": bool(partner_id),
        }
        return _create_tool_call(
            "predict_win_chance", "I ask the prediction model how likely we are to win.", arguments
        )
    return None


# ---- Reading the document --------------------------------------------------------


def _read_people(text: str) -> list[dict]:
    """Find the numbers and the jobs in a sentence. A job starts with a capital letter.

    >>> _read_people("1 Project Manager and 3 AI Engineers")
    [{'role': 'Project Manager', 'people': 1}, {'role': 'AI Engineer', 'people': 3}]
    """
    people = []
    for number, role in re.findall(r"(\d+) ([A-Z]\w+(?: [A-Z]\w+)*)", text):
        people.append({"role": role.removesuffix("s"), "people": int(number)})
    return people


def _read_calculation_input(tender_and_company_context: dict, partner_id: str) -> dict | None:
    """The arguments for calculate_profit, or None if the document does not say enough."""
    contract_terms = tender_details.find_contract_terms(tender_and_company_context["document_text"])
    if not contract_terms["value"] or not contract_terms["months"] or not contract_terms["team"]:
        return None

    available_people_by_role = tender_and_company_context["available_people_by_role"]
    team = []
    for needed_role in _read_people(contract_terms["team"]):
        role = needed_role["role"]
        people = needed_role["people"]
        if partner_id:  # the partner supplies the people that we don't have
            people = min(people, available_people_by_role.get(role, 0))
        if people == 0:
            continue
        if role not in available_people_by_role:
            return None  # we have no such job, so we can't know its cost
        team.append({"role": role, "people": people, "months": contract_terms["months"]})
    return {
        "contract_value": contract_terms["value"],
        "team": team,
        "other_costs": contract_terms["other_costs"],
        "partner_id": partner_id,
    }


def _find_unclear_requirements(tender_and_company_context: dict) -> list[str]:
    """The ids of the requirements that these rules can't read."""
    unclear_requirement_ids = []
    for requirement in tender_and_company_context["requirements"]:
        if not _plan_check(tender_and_company_context, requirement):
            unclear_requirement_ids.append(requirement["id"])
    return unclear_requirement_ids


# ---- Reading the evidence -----------------------------------------------------------


def _find_calls_of_tool(finished_tool_calls: list[dict], tool_name: str) -> list[dict]:
    """The finished calls of one tool."""
    calls_of_tool = []
    for tool_call in finished_tool_calls:
        if tool_call["tool_name"] == tool_name:
            calls_of_tool.append(tool_call)
    return calls_of_tool


def _find_failed_checks(finished_tool_calls: list[dict]) -> dict[str, dict]:
    """The checks that we did not pass, by requirement: {"M2": the tool call}"""
    failed_checks = {}
    for tool_call in finished_tool_calls:
        if tool_call["result"].get("met") is False:
            requirement_id = tool_call["arguments"]["requirement_id"]
            failed_checks[requirement_id] = tool_call
    return failed_checks


def _choose_partner(finished_tool_calls: list[dict], failed_checks: dict) -> str:
    """The first partner that may cover every gap, or "" if there is none."""
    partner_searches = _find_calls_of_tool(finished_tool_calls, "find_partner")
    if not failed_checks or not partner_searches:
        return ""

    # There is one search for each gap. A partner must be usable in all of them
    partners_that_cover_everything = _list_usable_partners(partner_searches[0])
    for partner_search in partner_searches[1:]:
        usable_partners = _list_usable_partners(partner_search)
        still_possible = [partner_id for partner_id in partners_that_cover_everything if partner_id in usable_partners]
        partners_that_cover_everything = still_possible

    if not partners_that_cover_everything:
        return ""
    return min(partners_that_cover_everything)  # R1 before R2, so the choice is always the same


def _list_usable_partners(partner_search: dict) -> list[str]:
    """The ids of the partners that one finished find_partner call allows."""
    usable_partner_ids = []
    for partner in partner_search["result"]["partners"]:
        if partner["usable"]:
            usable_partner_ids.append(partner["partner_id"])
    return usable_partner_ids


def _choose_best_calculation(finished_tool_calls: list[dict]) -> dict:
    """The standard team if it earns enough. If not, the way with the best margin."""
    standard_calculation = _find_calls_of_tool(finished_tool_calls, "calculate_profit")[0]["result"]
    if standard_calculation["good_enough"]:
        return standard_calculation
    best_calculation = None
    for tool_call in _find_calls_of_tool(finished_tool_calls, "compare_ways_to_deliver"):
        for calculation in tool_call["result"]["ways"]:
            if best_calculation is None or calculation["margin_pct"] > best_calculation["margin_pct"]:
                best_calculation = calculation
    return best_calculation or standard_calculation


# ---- Writing the answer ----------------------------------------------------------------


def _write_answer(
    tender_and_company_context: dict, finished_tool_calls: list[dict], failed_checks: dict, partner_id: str
) -> dict:
    """The input of submit_answer (see answer.py). The guardrails check it like an answer of the AI model."""
    # Step 1: Choose the decision, and write the texts that belong to it
    if failed_checks and not partner_id:
        decision_fields = _write_missing_requirement_answer(failed_checks)
    elif not _find_calls_of_tool(finished_tool_calls, "calculate_profit"):
        decision_fields = _write_questions_answer(tender_and_company_context)
    else:
        decision_fields = _write_profit_answer(tender_and_company_context, finished_tool_calls, partner_id)

    # Step 2: Give every requirement a status
    unclear_requirement_ids = _find_unclear_requirements(tender_and_company_context)
    requirements = []
    for requirement in tender_and_company_context["requirements"]:
        requirement_id = requirement["id"]
        if requirement_id in unclear_requirement_ids:
            status = "unclear"
        elif requirement_id not in failed_checks:
            status = "met"
        elif partner_id:
            status = "met_by_partner"
        else:
            status = "not_met"
        requirements.append({"id": requirement_id, "status": status})

    # Step 3: Put the answer together. decision_fields wins if both dictionaries have the same field
    answer = {
        "requirements": requirements,
        "quotes": [_choose_quote(finished_tool_calls, decision_fields["decision"])],
        "partner_id": partner_id,
        "cost_id": "",
        "questions": [],
    }
    return answer | decision_fields


def _write_missing_requirement_answer(failed_checks: dict) -> dict:
    """We miss a mandatory requirement and no partner may cover it: no_bid."""
    return {
        "decision": "no_bid",
        "summary": f"We don't meet {' and '.join(failed_checks)}, and it is mandatory. No partner may cover it. The agency would exclude our offer.",
        "risks": ["Weeks of work on an offer that would be excluded."],
        "next_steps": ["Use the time for another tender.", "Decide if this ability is worth building for later."],
    }


def _write_questions_answer(tender_and_company_context: dict) -> dict:
    """The document does not say enough for a calculation: ask_first."""
    questions = []
    for requirement_id in _find_unclear_requirements(tender_and_company_context):
        questions.append(f"Can you explain requirement {requirement_id}?")
    if not tender_and_company_context["requirements"]:
        questions.append("Which requirements are mandatory?")
    if not _read_calculation_input(tender_and_company_context, partner_id=""):
        questions += ["What is the contract value?", "How long is the contract?", "Which team do you expect?"]
    return {
        "decision": "ask_first",
        "questions": questions,
        "summary": "The document does not say enough. We can't check our ability or the cost yet.",
        "risks": ["We could price the wrong work."],
        "next_steps": ["Send the questions to the agency.", "Start the agent again when you have the answers."],
    }


def _write_profit_answer(tender_and_company_context: dict, finished_tool_calls: list[dict], partner_id: str) -> dict:
    """Every requirement is covered. Now the margin decides: bid, raise_price or no_bid."""
    calculation = _choose_best_calculation(finished_tool_calls)
    margin_sentence = (
        f"The expected margin is {calculation['margin_pct']}%, and our minimum is {calculation['minimum_margin_pct']}%."
    )

    if calculation["good_enough"] and partner_id:
        partner_name = tender_and_company_context["partner_names_by_id"].get(partner_id, "")
        return {
            "decision": "bid_with_partner",
            "cost_id": calculation["cost_id"],
            "summary": f"{partner_name} covers what we lack. {margin_sentence}",
            "risks": ["The agency must agree to the partner in writing."],
            "next_steps": ["Agree terms with the partner.", "Reserve the team.", "Prepare the offer."],
        }
    if calculation["good_enough"]:
        return {
            "decision": "bid",
            "cost_id": calculation["cost_id"],
            "summary": f"We meet every requirement. {margin_sentence}",
            "risks": ["The costs are estimates."],
            "next_steps": ["Reserve the team.", "Prepare the offer."],
        }
    if is_small_price_rise(calculation):
        lowest_price = calculation["lowest_good_price"]
        return {
            "decision": "raise_price",
            "cost_id": calculation["cost_id"],
            "summary": f"We have the skills, but the profit is too low. {margin_sentence} The price must be at least SAR {lowest_price:,}.",
            "risks": ["A higher price may lose the tender."],
            "next_steps": ["Review the price with sales.", "Prepare the offer with the new price."],
        }
    return {
        "decision": "no_bid",
        "cost_id": calculation["cost_id"],
        "summary": f"No way of doing this work makes enough profit. {margin_sentence}",
        "risks": ["We would lose money."],
        "next_steps": ["Use the time for another tender."],
    }


def _choose_quote(finished_tool_calls: list[dict], decision: str) -> dict:
    """Copy the text of a rule that fits the decision. We copy real words and never write them."""
    if decision == "bid_with_partner":
        rule_id = settings().partner_rule
        return {"rule_id": rule_id, "quote": rulebook.load_rules()[rule_id]["text"]}

    search_word_by_decision = {"no_bid": "excluded", "ask_first": "questions"}
    search_word = search_word_by_decision.get(decision, "Commercial Registration")
    found_rules = []
    for tool_call in _find_calls_of_tool(finished_tool_calls, "search_rules"):
        found_rules += tool_call["result"]["rules"]
    for rule in found_rules:
        if search_word in rule["text"]:
            return {"rule_id": rule["rule_id"], "quote": rule["text"]}
    return {"rule_id": found_rules[0]["rule_id"], "quote": found_rules[0]["text"]}
