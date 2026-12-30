"""Checks a recommendation against what the tools really returned. No AI in here.

A model can write a confident paragraph that its own evidence does not support.
Nothing reaches a manager until every point below holds.
"""

from . import rag
from .tools import SubmitRecommendation


def _tidy(text: str) -> str:
    return " ".join(rag.plain(text).split()).lower()


def find_problems(case: dict, ledger: dict, r: SubmitRecommendation) -> list[str]:
    problems: list[str] = []
    requirements = {q["id"]: q["text"] for q in case["requirements"]}
    needed = ["read_tender", "predict_fit", "search_regulations"]
    used = [entry["tool"] for entry in ledger["log"]]
    if unused := [t for t in needed if t not in used]:
        problems.append(f"Not done yet: {', '.join(unused)}.")

    # Every requirement is answered once, and the answer matches the tool results.
    answers = {a.id: a for a in r.requirements}
    if len(answers) != len(r.requirements):
        problems.append("A requirement is answered twice.")
    if missing := [q for q in requirements if q not in answers]:
        problems.append(f"No answer for: {', '.join(missing)}.")
    if unknown := [a for a in answers if a not in requirements]:
        problems.append(f"These requirements do not exist: {', '.join(unknown)}.")
    for number, answer in answers.items():
        if number not in requirements:
            continue
        checks = ledger["checks"].get(number, [])
        passed = bool(checks) and all(c["ok"] for c in checks)
        if answer.status in ("met", "not_met") and not checks:
            problems.append(f"{number}: no tool has checked this. Check it, or say it is unclear.")
        elif answer.status == "met" and not passed:
            problems.append(f"{number}: you say it is met, but the check says: {checks[-1]['detail']}.")
        elif answer.status == "not_met" and passed:
            problems.append(f"{number}: you say it is not met, but the check passed.")
        elif answer.status == "met_by_partner" and number not in ledger["partners"].get(r.partner_id, []):
            problems.append(f"{number}: the tools did not confirm that partner {r.partner_id or '(none)'} may cover this.")

    # Quotes are real, and come from the law that applies.
    if not r.citations:
        problems.append("Cite at least one article of the law.")
    for c in r.citations:
        article = rag.articles().get(c.article_id)
        if not article or c.article_id not in ledger["articles"]:
            problems.append(f"{c.article_id} was not among your search results.")
        elif article["regime"] not in (case["regime"], "both"):
            problems.append(f"{c.article_id} is from a law that does not apply to this tender.")
        elif len(c.quote.strip()) < 12 or _tidy(c.quote) not in _tidy(article["text"] + "\n" + article["text_en"]):
            problems.append(f"{c.article_id}: the quote is not in the article. Copy the words exactly.")

    # The decision follows from the evidence.
    statuses = [a.status for a in answers.values()]
    finance = ledger["finances"].get(r.finance_id)
    if r.finance_id and not finance:
        problems.append(f"There is no calculation {r.finance_id}.")
    if finance and finance["partner_id"] != r.partner_id:
        problems.append("The calculation and the recommendation use different partners.")

    if r.decision in ("bid", "bid_with_partner"):
        if not requirements:
            problems.append("There are no known requirements, so a bid can't be justified. Ask for information.")
        if "not_met" in statuses or "unclear" in statuses:
            problems.append("You can't recommend a bid while a mandatory requirement is not met or unclear.")
        if not finance:
            problems.append("A bid needs a calculation.")
        elif not finance["meets_policy"]:
            problems.append(f"The margin is {finance['margin_pct']}%, below the {finance['minimum_margin_pct']}% policy.")
    if r.decision == "bid" and "met_by_partner" in statuses:
        problems.append("A requirement depends on a partner, so the decision is bid_with_partner.")
    if r.decision == "bid_with_partner" and "met_by_partner" not in statuses:
        problems.append("No requirement needs a partner, so the decision is not bid_with_partner.")
    if r.decision == "revise_price":
        if "not_met" in statuses or "unclear" in statuses:
            problems.append("Changing the price does not fix a missing requirement.")
        if not ledger["compared"]:
            problems.append("Compare the delivery options before asking for a new price.")
        if not finance or finance["meets_policy"]:
            problems.append("Revising the price needs a calculation that misses the minimum margin.")
    if r.decision == "no_bid" and "not_met" not in statuses:
        unprofitable = ledger["compared"] and not any(f["meets_policy"] for f in ledger["finances"].values())
        if not unprofitable:
            problems.append("Nothing in your evidence rules this out. No bid needs a failed requirement or no profitable option.")
    if r.decision == "need_info":
        if not r.questions:
            problems.append("Write the questions the agency should answer.")
        if requirements and "unclear" not in statuses:
            problems.append("No requirement is unclear, so make a decision.")
    return problems
