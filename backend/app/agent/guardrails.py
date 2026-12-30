"""The guardrails: checks that the answer must pass. There is no AI in the checks.

An AI model can write a confident paragraph that its own evidence does not support. So plain code
compares the answer with the notebook (what the tools really found). If something is wrong, the
answer goes back to the agent with a list of problems. Nothing reaches a person until every check passes.

    input:   the requirements of the tender, the notebook, the answer
    output:  a list of problems in plain English. An empty list means: the answer is good
"""

from pydantic import ValidationError

from ..config import settings
from ..rag import rulebook
from .answer import Answer, RequirementAnswer

SHORTEST_QUOTE = 12  # characters. A shorter quote proves nothing
MOST_FORMAT_PROBLEMS = 5

# The checks in words, for the Langfuse record
WHAT_IS_CHECKED = [
    "The tender was read and the rulebook was searched.",
    "Every requirement is answered once, and each answer agrees with the tool results.",
    "A partner only covers what the tools confirmed.",
    "Every quote is word for word in a rule that the search found.",
    "The calculation exists and uses the same partner.",
    "The decision follows from the requirements, the margin and the ways to deliver.",
]


def find_problems(requirements: list[dict], notebook: dict, answer: Answer) -> list[str]:
    """Every problem of an answer.

    Example of the result: ["M3: you say we meet it, but the check says: 0 finished projects, 2 needed."]
    """
    problems = []
    problems += _check_work_is_done(requirements, notebook, answer)
    problems += _check_requirements(requirements, notebook, answer)
    problems += _check_quotes(notebook, answer)
    problems += _check_calculation(notebook, answer)
    problems += _check_decision(requirements, notebook, answer)
    return problems


def describe_format_problems(error: ValidationError) -> list[str]:
    """When the answer does not even have the right shape. Example: "decision: Field required"."""
    problems = []
    for detail in error.errors()[:MOST_FORMAT_PROBLEMS]:
        field = ".".join(str(part) for part in detail["loc"])
        problems.append(f"{field}: {detail['msg']}")
    return problems


# ---- 1. Did the agent do its work? ---------------------------------------------------


def _check_work_is_done(requirements: list[dict], notebook: dict, answer: Answer) -> list[str]:
    problems = []
    used_tools = {entry["tool"] for entry in notebook["log"]}
    for tool in ("read_tender", "search_rules"):
        if tool not in used_tools:
            problems.append(f"Not done yet: {tool}.")
    if not requirements and answer.decision != "ask_first":
        problems.append("First list the requirements with note_requirements.")
    return problems


# ---- 2. Does every requirement agree with the tools? ------------------------------------


def _check_requirements(requirements: list[dict], notebook: dict, answer: Answer) -> list[str]:
    problems = []
    expected_ids = [requirement["id"] for requirement in requirements]
    answered_ids = [requirement.id for requirement in answer.requirements]
    if sorted(answered_ids) != sorted(expected_ids):
        problems.append(f"Answer each of these once: {', '.join(expected_ids)}.")

    for requirement in answer.requirements:
        problem = _check_one_requirement(requirement, notebook, answer.partner_id)
        if problem:
            problems.append(f"{requirement.id}: {problem}")
    return problems


def _check_one_requirement(requirement: RequirementAnswer, notebook: dict, partner_id: str) -> str | None:
    """Compare one claim with the checks in the notebook. Returns the problem, or None."""
    status = requirement.status
    checks = notebook["checks"].get(requirement.id, [])
    failed_checks = [check for check in checks if not check["ok"]]

    if status in ("met", "not_met") and not checks:
        return "no tool checked this. Check it, or say it is unclear."
    if status == "met" and failed_checks:
        return f"you say we meet it, but the check says: {failed_checks[0]['detail']}."
    if status == "not_met" and not failed_checks:
        return "you say we don't meet it, but the check passed."

    if status == "met_by_partner":
        covered_by_partner = notebook["partners"].get(partner_id, [])
        if requirement.id not in covered_by_partner:
            return f"the tools did not confirm that partner {partner_id or '(none)'} may cover this."
        if any(check["tool"] == "check_projects" for check in failed_checks):
            return "a partner can bring people and certificates, but not our missing experience."
    return None


# ---- 3. Are the quotes real? ---------------------------------------------------------------


def _check_quotes(notebook: dict, answer: Answer) -> list[str]:
    if not answer.quotes:
        return ["Quote at least one rule."]
    problems = []
    for quote in answer.quotes:
        if quote.rule_id not in notebook["rules"]:
            problems.append(f"{quote.rule_id} was not in your search results.")
            continue
        rule_text = rulebook.load_rules()[quote.rule_id]["text"]
        is_long_enough = len(quote.quote.strip()) >= SHORTEST_QUOTE
        is_in_the_rule = _normalize(quote.quote) in _normalize(rule_text)
        if not is_long_enough or not is_in_the_rule:
            problems.append(f"{quote.rule_id}: the quote is not in the rule. Copy the words exactly.")
    return problems


def _normalize(text: str) -> str:
    """Small letters and single spaces, so a line break does not make a quote wrong."""
    return " ".join(text.split()).lower()


# ---- 4. Is the calculation real? --------------------------------------------------------------


def _check_calculation(notebook: dict, answer: Answer) -> list[str]:
    problems = []
    calculation = notebook["costs"].get(answer.cost_id)
    if answer.cost_id and not calculation:
        problems.append(f"There is no calculation {answer.cost_id}.")
    if calculation and calculation["partner_id"] != answer.partner_id:
        problems.append("The calculation and the answer use different partners.")
    return problems


# ---- 5. Does the decision follow from the evidence? ----------------------------------------------


def _check_decision(requirements: list[dict], notebook: dict, answer: Answer) -> list[str]:
    """Each decision has its own rules."""
    if answer.decision in ("bid", "bid_with_partner"):
        return _check_bid(requirements, notebook, answer)
    if answer.decision == "raise_price":
        return _check_raise_price(notebook, answer)
    if answer.decision == "no_bid":
        return _check_no_bid(notebook, answer)
    return _check_ask_first(requirements, notebook, answer)


def _has_status(answer: Answer, *statuses: str) -> bool:
    """Does any requirement have one of these statuses?"""
    return any(requirement.status in statuses for requirement in answer.requirements)


def _check_bid(requirements: list[dict], notebook: dict, answer: Answer) -> list[str]:
    """A bid needs every requirement covered, and a good margin."""
    problems = []
    calculation = notebook["costs"].get(answer.cost_id)
    if not requirements or _has_status(answer, "not_met", "unclear"):
        problems.append("You can't say bid while a requirement is missing or unclear.")
    if not calculation or not calculation["good_enough"]:
        problems.append("A bid needs a calculation with a margin above our minimum.")

    says_with_partner = answer.decision == "bid_with_partner"
    needs_partner = _has_status(answer, "met_by_partner")
    if says_with_partner != needs_partner:
        problems.append("Say bid_with_partner when a partner covers a requirement, and only then.")
    return problems


def _check_raise_price(notebook: dict, answer: Answer) -> list[str]:
    """Only the price is the problem, and a small rise fixes it."""
    problems = []
    calculation = notebook["costs"].get(answer.cost_id)
    requirement_is_open = _has_status(answer, "not_met", "unclear")
    margin_is_too_low = bool(calculation) and not calculation["good_enough"]
    if requirement_is_open or not notebook["compared"] or not margin_is_too_low:
        problems.append(
            "raise_price needs: every requirement covered, the ways to deliver compared, and a margin that is too low."
        )
    if calculation and not is_small_price_rise(calculation):
        limit = settings().max_price_rise_pct
        problems.append(f"The price would have to rise by more than {limit:g}%. That is a no_bid.")
    return problems


def _check_no_bid(notebook: dict, answer: Answer) -> list[str]:
    """We say no only for a reason: a missing requirement, or every way to deliver earns too little."""
    some_way_is_profitable = any(calculation["good_enough"] for calculation in notebook["costs"].values())
    no_way_makes_profit = notebook["compared"] and not some_way_is_profitable
    if _has_status(answer, "not_met") or no_way_makes_profit:
        return []
    return ["Nothing you found rules this out. no_bid needs a missing requirement, or no way to make enough profit."]


def _check_ask_first(requirements: list[dict], notebook: dict, answer: Answer) -> list[str]:
    """We ask only if something is really missing, and we must have questions."""
    everything_is_clear = bool(requirements) and not _has_status(answer, "unclear") and bool(notebook["costs"])
    if not answer.questions or everything_is_clear:
        return ["ask_first needs something unclear or missing, and questions for the agency."]
    return []


def is_small_price_rise(calculation: dict) -> bool:
    """Can a small price rise fix the margin? MAX_PRICE_RISE_PCT in the .env file is the limit."""
    needed_price = calculation["lowest_good_price"]
    highest_price = calculation["contract_value"] * (1 + settings().max_price_rise_pct / 100)
    return bool(needed_price) and needed_price <= highest_price
