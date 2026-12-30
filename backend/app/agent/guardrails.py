"""The guardrails: checks that the answer must pass. There is no AI in the checks.

An AI model can write a confident paragraph that its own evidence does not support. So plain code
compares the answer with the evidence (what the tools really found). If something is wrong, the
answer goes back to the agent with a list of problems. Nothing reaches a person until every check passes.

    input:   the requirements of the tender, the evidence, the answer
    output:  a list of problems in plain English. An empty list means: the answer is good

validate_answer() in graph.py uses this file.
"""

from pydantic import ValidationError

from ..config import settings
from ..rag import rulebook
from .answer import FinalAnswer, RequirementAnswer

MINIMUM_QUOTE_LENGTH = 12  # characters. A shorter quote proves nothing
MAXIMUM_FORMAT_PROBLEMS = 5


def find_answer_problems(requirements: list[dict], tool_evidence: dict, answer: FinalAnswer) -> list[str]:
    """Every problem of an answer.

    The agent reads these sentences and corrects its answer. So each one says what is wrong.

    Example of the result: ["M3: you say we meet it, but the check says: 0 finished projects, 2 needed."]
    """
    problems = []
    problems += _check_work_is_done(requirements, tool_evidence, answer)
    problems += _check_requirements(requirements, tool_evidence, answer)
    problems += _check_quotes(tool_evidence, answer)
    problems += _check_calculation(tool_evidence, answer)
    problems += _check_decision(requirements, tool_evidence, answer)
    return problems


def describe_format_problems(error: ValidationError) -> list[str]:
    """When the answer does not even have the right shape. Example: "decision: Field required"."""
    problems = []
    for format_error in error.errors()[:MAXIMUM_FORMAT_PROBLEMS]:
        # "loc" says where the problem is: ("requirements", 0, "status") -> "requirements.0.status"
        location_parts = [str(location_part) for location_part in format_error["loc"]]
        problems.append(f"{'.'.join(location_parts)}: {format_error['msg']}")
    return problems


# ---- 1. Did the agent do its work? ---------------------------------------------------


def _check_work_is_done(requirements: list[dict], tool_evidence: dict, answer: FinalAnswer) -> list[str]:
    """The agent must read the document and the rules before it can judge."""
    problems = []
    used_tool_names = [tool_call["tool_name"] for tool_call in tool_evidence["finished_tool_calls"]]
    for tool_name in ("read_tender", "search_rules"):
        if tool_name not in used_tool_names:
            problems.append(f"Not done yet: {tool_name}.")
    if not requirements and answer.decision != "ask_first":
        problems.append("First list the requirements with note_requirements.")
    return problems


# ---- 2. Does every requirement agree with the tools? ------------------------------------


def _check_requirements(requirements: list[dict], tool_evidence: dict, answer: FinalAnswer) -> list[str]:
    """Every requirement is answered exactly once, and each answer agrees with the tools."""
    problems = []
    expected_ids = [requirement["id"] for requirement in requirements]
    answered_ids = [requirement.id for requirement in answer.requirements]
    if sorted(answered_ids) != sorted(expected_ids):
        problems.append(f"Answer each of these once: {', '.join(expected_ids)}.")

    for requirement in answer.requirements:
        problem = _compare_requirement_with_checks(requirement, tool_evidence, answer.partner_id)
        if problem:
            problems.append(f"{requirement.id}: {problem}")
    return problems


def _compare_requirement_with_checks(
    requirement: RequirementAnswer, tool_evidence: dict, partner_id: str
) -> str | None:
    """Compare one claim with the checks in the evidence. Returns the problem, or None."""
    status = requirement.status
    checks = tool_evidence["requirement_checks"].get(requirement.id, [])
    failed_checks = []
    our_experience_is_missing = False
    for check in checks:
        if not check["passed"]:
            failed_checks.append(check)
            if check["tool_name"] == "check_projects":
                our_experience_is_missing = True

    # We say "yes" or "no" ourselves: a tool must have found the same
    if status in ("met", "not_met") and not checks:
        return "no tool checked this. Check it, or say it is unclear."
    if status == "met" and failed_checks:
        return f"you say we meet it, but the check says: {failed_checks[0]['failure_reason']}."
    if status == "not_met" and not failed_checks:
        return "you say we don't meet it, but the check passed."

    # We say that a partner covers it: find_partner must have confirmed exactly this partner
    if status == "met_by_partner":
        requirements_covered_by_partner = tool_evidence["requirements_covered_by_partner"].get(partner_id, [])
        if requirement.id not in requirements_covered_by_partner:
            return f"the tools did not confirm that partner {partner_id or '(none)'} may cover this."
        if our_experience_is_missing:
            return "a partner can bring people and certificates, but not our missing experience."
    return None


# ---- 3. Are the quotes real? ---------------------------------------------------------------


def _check_quotes(tool_evidence: dict, answer: FinalAnswer) -> list[str]:
    """Every quote is word for word in a rule, and the search really found that rule."""
    if not answer.quotes:
        return ["Quote at least one rule."]
    problems = []
    for quote in answer.quotes:
        if quote.rule_id not in tool_evidence["found_rule_ids"]:
            problems.append(f"{quote.rule_id} was not in your search results.")
            continue
        rule_text = rulebook.load_rules()[quote.rule_id]["text"]
        is_long_enough = len(quote.quote.strip()) >= MINIMUM_QUOTE_LENGTH
        is_in_the_rule = _normalize_text(quote.quote) in _normalize_text(rule_text)
        if not is_long_enough or not is_in_the_rule:
            problems.append(f"{quote.rule_id}: the quote is not in the rule. Copy the words exactly.")
    return problems


def _normalize_text(text: str) -> str:
    """Small letters and single spaces, so a line break does not make a quote wrong."""
    return " ".join(text.split()).lower()


# ---- 4. Is the calculation real? --------------------------------------------------------------


def _check_calculation(tool_evidence: dict, answer: FinalAnswer) -> list[str]:
    """The answer only names a number such as C1. The money itself comes from our calculator."""
    problems = []
    calculation = tool_evidence["calculations"].get(answer.cost_id)
    if answer.cost_id and not calculation:
        problems.append(f"There is no calculation {answer.cost_id}.")
    if calculation and calculation["partner_id"] != answer.partner_id:
        problems.append("The calculation and the answer use different partners.")
    return problems


# ---- 5. Does the decision follow from the evidence? ----------------------------------------------


def _check_decision(requirements: list[dict], tool_evidence: dict, answer: FinalAnswer) -> list[str]:
    """Each decision has its own rules."""
    if answer.decision in ("bid", "bid_with_partner"):
        return _check_bid(requirements, tool_evidence, answer)
    if answer.decision == "raise_price":
        return _check_raise_price(tool_evidence, answer)
    if answer.decision == "no_bid":
        return _check_no_bid(tool_evidence, answer)
    return _check_ask_first(requirements, tool_evidence, answer)


def _has_requirement_status(answer: FinalAnswer, *statuses: str) -> bool:
    """Does any requirement have one of these statuses?

    The * means: any number of values. Example: _has_requirement_status(answer, "not_met", "unclear")
    """
    for requirement in answer.requirements:
        if requirement.status in statuses:
            return True
    return False


def _check_bid(requirements: list[dict], tool_evidence: dict, answer: FinalAnswer) -> list[str]:
    """A bid needs every requirement covered, and a good margin."""
    problems = []
    calculation = tool_evidence["calculations"].get(answer.cost_id)
    if not requirements or _has_requirement_status(answer, "not_met", "unclear"):
        problems.append("You can't say bid while a requirement is missing or unclear.")
    if not calculation or not calculation["good_enough"]:
        problems.append("A bid needs a calculation with a margin above our minimum.")

    answer_includes_partner = answer.decision == "bid_with_partner"
    needs_partner = _has_requirement_status(answer, "met_by_partner")
    if answer_includes_partner != needs_partner:
        problems.append("Say bid_with_partner when a partner covers a requirement, and only then.")
    return problems


def _check_raise_price(tool_evidence: dict, answer: FinalAnswer) -> list[str]:
    """Only the price is the problem, and a small rise fixes it."""
    problems = []
    calculation = tool_evidence["calculations"].get(answer.cost_id)
    some_requirement_is_not_covered = _has_requirement_status(answer, "not_met", "unclear")
    margin_is_too_low = bool(calculation) and not calculation["good_enough"]
    if some_requirement_is_not_covered or not tool_evidence["delivery_options_compared"] or not margin_is_too_low:
        problems.append(
            "raise_price needs: every requirement covered, the ways to deliver compared, and a margin that is too low."
        )
    if calculation and not is_small_price_rise(calculation):
        maximum_rise_pct = settings().max_price_rise_pct
        problems.append(f"The price would have to rise by more than {maximum_rise_pct:g}%. That is a no_bid.")
    return problems


def _check_no_bid(tool_evidence: dict, answer: FinalAnswer) -> list[str]:
    """We say no only for a reason: a missing requirement, or every way to deliver earns too little."""
    some_option_is_profitable = False
    for calculation in tool_evidence["calculations"].values():
        if calculation["good_enough"]:
            some_option_is_profitable = True

    no_option_is_profitable = tool_evidence["delivery_options_compared"] and not some_option_is_profitable
    if _has_requirement_status(answer, "not_met") or no_option_is_profitable:
        return []
    return ["Nothing you found rules this out. no_bid needs a missing requirement, or no way to make enough profit."]


def _check_ask_first(requirements: list[dict], tool_evidence: dict, answer: FinalAnswer) -> list[str]:
    """We ask only if something is really missing, and we must have questions."""
    has_calculation = bool(tool_evidence["calculations"])
    has_unclear_requirement = _has_requirement_status(answer, "unclear")
    everything_is_clear = bool(requirements) and has_calculation and not has_unclear_requirement
    if not answer.questions or everything_is_clear:
        return ["ask_first needs something unclear or missing, and questions for the agency."]
    return []


def is_small_price_rise(calculation: dict) -> bool:
    """Can a small price rise fix the margin? MAX_PRICE_RISE_PCT in the .env file is the limit.

    The built-in rules use this too, so they and the guardrails always agree.
    """
    lowest_acceptable_price = calculation["lowest_good_price"]
    highest_allowed_price = calculation["contract_value"] * (1 + settings().max_price_rise_pct / 100)
    return bool(lowest_acceptable_price) and lowest_acceptable_price <= highest_allowed_price
