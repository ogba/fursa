"""The agent's final answer, and the checks it must pass. There is no AI in the checks.

A model can write a confident paragraph that its own evidence does not support.
So nothing reaches you until every point below holds.
"""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from ..config import settings
from ..rag import rulebook


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class RequirementAnswer(Strict):
    id: str
    status: Literal["met", "met_by_partner", "not_met", "unclear"]


class Quote(Strict):
    rule_id: str
    quote: str = Field(description="Words copied exactly from the rule")


class Answer(Strict):
    """Hand in the finished answer, on its own. It is compared with your tool results and comes back if something is wrong."""

    decision: Literal["bid", "bid_with_partner", "raise_price", "no_bid", "ask_first"]
    summary: str = Field(description="Two to four short, simple sentences with the main reasons.")
    requirements: list[RequirementAnswer]
    quotes: list[Quote]
    cost_id: str = Field(description='The calculation you rely on, such as C1, or "" if there is none.')
    partner_id: str = Field(description='The chosen partner, or "".')
    risks: list[str]
    questions: list[str] = Field(description="Questions for the agency. Needed for ask_first.")
    next_steps: list[str]


def _tidy(text: str) -> str:
    return " ".join(text.split()).lower()


def _small_rise(cost: dict) -> bool:
    price = cost["lowest_good_price"]
    return bool(price) and price <= cost["contract_value"] * (1 + settings().max_price_rise_pct / 100)


# What problems() looks at, in words, for the record.
CHECKED = [
    "The tender was read and the rulebook was searched.",
    "Every requirement is answered once, and each answer agrees with the tool results.",
    "A partner only covers what the tools confirmed.",
    "Every quote is word for word in a rule that the search found.",
    "The calculation exists and uses the same partner.",
    "The decision follows from the requirements, the margin and the ways to deliver.",
]


def problems(requirements: list[dict], book: dict, a: Answer) -> list[str]:
    out: list[str] = []
    wanted, statuses = [r["id"] for r in requirements], [x.status for x in a.requirements]
    used = {entry["tool"] for entry in book["log"]}
    out += [f"Not done yet: {tool}." for tool in ("read_tender", "search_rules") if tool not in used]

    if not wanted and a.decision != "ask_first":
        out.append("First list the requirements with note_requirements.")

    # Every requirement is answered once, and the answer matches the tool results.
    if sorted(x.id for x in a.requirements) != sorted(wanted):
        out.append(f"Answer each of these once: {', '.join(wanted)}.")
    for x in a.requirements:
        checks = book["checks"].get(x.id, [])
        failed = [c["detail"] for c in checks if not c["ok"]]
        if x.status in ("met", "not_met") and not checks:
            out.append(f"{x.id}: no tool checked this. Check it, or say it is unclear.")
        elif x.status == "met" and failed:
            out.append(f"{x.id}: you say we meet it, but the check says: {failed[0]}.")
        elif x.status == "not_met" and not failed:
            out.append(f"{x.id}: you say we don't meet it, but the check passed.")
        elif x.status == "met_by_partner" and x.id not in book["partners"].get(a.partner_id, []):
            out.append(f"{x.id}: the tools did not confirm that partner {a.partner_id or '(none)'} may cover this.")
        elif x.status == "met_by_partner" and any(c["tool"] == "check_projects" and not c["ok"] for c in checks):
            out.append(f"{x.id}: a partner can bring people and certificates, but not our missing experience.")

    # Quotes are real words from rules the agent found.
    if not a.quotes:
        out.append("Quote at least one rule.")
    for q in a.quotes:
        if q.rule_id not in book["rules"]:
            out.append(f"{q.rule_id} was not in your search results.")
        elif len(q.quote.strip()) < 12 or _tidy(q.quote) not in _tidy(rulebook.rules()[q.rule_id]["text"]):
            out.append(f"{q.rule_id}: the quote is not in the rule. Copy the words exactly.")

    # The decision follows from the evidence.
    cost, blocked = book["costs"].get(a.cost_id), "not_met" in statuses or "unclear" in statuses
    if a.cost_id and not cost:
        out.append(f"There is no calculation {a.cost_id}.")
    if cost and cost["partner_id"] != a.partner_id:
        out.append("The calculation and the answer use different partners.")
    if a.decision in ("bid", "bid_with_partner"):
        if blocked or not wanted:
            out.append("You can't say bid while a requirement is missing or unclear.")
        if not cost or not cost["good_enough"]:
            out.append("A bid needs a calculation with a margin above our minimum.")
        if (a.decision == "bid_with_partner") != ("met_by_partner" in statuses):
            out.append("Say bid_with_partner when a partner covers a requirement, and only then.")
    if a.decision == "raise_price" and (blocked or not book["compared"] or not cost or cost["good_enough"]):
        out.append(
            "raise_price needs: every requirement covered, the ways to deliver compared, and a margin that is too low."
        )
    if a.decision == "raise_price" and cost and not _small_rise(cost):
        out.append(f"The price would have to rise by more than {settings().max_price_rise_pct:g}%. That is a no_bid.")
    profitable = not book["compared"] or any(c["good_enough"] for c in book["costs"].values())
    if a.decision == "no_bid" and "not_met" not in statuses and profitable:
        out.append(
            "Nothing you found rules this out. no_bid needs a missing requirement, or no way to make enough profit."
        )
    if a.decision == "ask_first" and (not a.questions or (wanted and "unclear" not in statuses and book["costs"])):
        out.append("ask_first needs something unclear or missing, and questions for the agency.")
    return out
