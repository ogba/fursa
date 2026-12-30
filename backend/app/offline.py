"""Written rules that replace the AI model when there is no internet or API key.

The rules look at the tool results so far (the log) and pick the next step:

    1. read the tender          4. look for a partner if something is missing
    2. model + law search       5. calculate the money
    3. check each requirement   6. submit

They only understand simple sentences, like the ones in our demo documents.
A requirement they can't read becomes "unclear". They never guess.
"""

import json
import re

from .config import settings


def next_step(case: dict, log: list[dict], note: str) -> dict:
    steps = choose(case, log, note)
    calls = []
    for number, (tool, args) in enumerate(steps):
        calls.append({
            "type": "function_call",
            "call_id": f"offline_{len(log)}_{number}",
            "name": tool,
            "arguments": json.dumps(args, ensure_ascii=False),
        })
    return {"items": calls, "usage": {"calls": 0, "seconds": 0, "input": 0, "cached": 0, "output": 0}}


def results(log: list[dict], tool: str) -> list[dict]:
    """Everything one tool has returned so far."""
    return [entry for entry in log if entry["tool"] == tool]


def choose(case: dict, log: list[dict], note: str) -> list[tuple[str, dict]]:
    if not log:
        return [("read_tender", {"why": "See what the tender asks for."})]
    if note:
        return look_again(log, note)
    if not results(log, "predict_fit"):
        return [("predict_fit", {"why": "See if this work is in our field."}), first_search(case)]

    checks = [step for need in case["requirements"] if (step := check_for(case, need))]
    if checks and not any(entry["args"].get("requirement_id") for entry in log):
        return checks

    failed = failed_requirements(log)
    if failed and not results(log, "find_partners"):
        return [partner_search(number, entry) for number, entry in failed.items()]

    partner = best_partner(log, failed)
    if can_price(case, log, failed, partner):
        budget = read_budget(case, partner)
        if not results(log, "calculate_finances"):
            return [("calculate_finances", {"why": "See if the work makes enough profit.", "delivery_option": "standard", **budget})]
        first = results(log, "calculate_finances")[0]["result"]
        if not first["meets_policy"] and not results(log, "compare_delivery_options"):
            return [("compare_delivery_options", {"why": "The margin is too low. Try other ways to deliver.", **budget})]

    return [("submit_recommendation", recommend(case, log, failed, partner))]


# ---- Reading simple sentences ----------------------------------------------

def read_people(text: str) -> list[dict]:
    """'1 Project Manager and 3 AI Engineers' -> two roles with a number each."""
    people = []
    for number, role in re.findall(r"(\d+) ([A-Z]\w+(?: [A-Z]\w+)*)", text):
        people.append({"role": role.removesuffix("s"), "people": int(number)})
    return people


def read_certificates(case: dict, text: str) -> list[str]:
    known = {c["name"] for c in case["company"]["all_certifications"]}
    for partner in case["company"]["partners"]:
        known.update(partner["certifications"])
    named = [name for name in sorted(known) if name.lower() in text.lower()]
    if named:
        return named
    other = re.search(r"hold a (?:valid )?(.+?)(?: certificate| licence|\.|$)", text)
    return [other[1]] if other else []


def check_for(case: dict, need: dict) -> tuple[str, dict] | None:
    """Pick the tool that can check one requirement."""
    number, text = need["id"], need["text"]
    projects = re.search(r"(\d+) completed projects? in (.+?)\.?$", text)
    if projects:
        return "check_experience", {
            "why": "Look for similar work we finished.", "requirement_id": number,
            "field": projects[2], "projects_needed": int(projects[1]),
        }
    if "available" in text and read_people(text):
        return "check_team", {"why": "See if enough people are free.", "requirement_id": number, "people": read_people(text)}
    if read_certificates(case, text):
        return "check_certifications", {
            "why": "Check the certificates we hold.", "requirement_id": number, "certifications": read_certificates(case, text),
        }
    return None


def read_budget(case: dict, partner: str = "") -> dict | None:
    text = "\n".join(document["text"] for document in case["documents"])
    lines = dict(re.findall(r"^(Contract value|Duration|Team|Other costs): (.+)$", text, re.MULTILINE))
    if "Contract value" not in lines or "Duration" not in lines or "Team" not in lines:
        return None

    def number(value: str) -> int:
        return int(re.sub(r"\D", "", value) or 0)

    team = []
    for need in read_people(lines["Team"]):
        people = need["people"]
        if partner:  # the partner supplies the people we don't have
            free = [e for e in case["company"]["employees"] if e["role"] == need["role"] and e["available"]]
            people = min(people, len(free))
        if people:
            team.append({"role": need["role"], "people": people, "months": number(lines["Duration"])})
    return {
        "contract_value": number(lines["Contract value"]), "team": team,
        "other_costs": number(lines.get("Other costs", "")), "partner_id": partner,
    }


# ---- Choosing the next step ------------------------------------------------

def first_search(case: dict) -> tuple[str, dict]:
    if case["requirements"]:
        why, query = "Find what the law asks every bidder to have.", "الوثائق المطلوبة من المتنافس السجل التجاري والتراخيص"
    else:
        why, query = "Find how a bidder asks the agency questions.", "استفسارات المتنافسين عن وثائق المنافسة والرد عليها"
    return "search_regulations", {"why": why, "query": query}


def look_again(log: list[dict], note: str) -> list[tuple[str, dict]]:
    """The manager asked a question. Search the law for it and look at the money again."""
    steps = [("search_regulations", {"why": "Look into the manager's question.", "query": note})]
    money = results(log, "calculate_finances")
    if money:
        budget = {k: v for k, v in money[-1]["args"].items() if k != "delivery_option"}
        steps.append(("compare_delivery_options", {**budget, "why": "See if another way of working is better."}))
    return steps


def failed_requirements(log: list[dict]) -> dict[str, dict]:
    failed = {}
    for tool in ("check_certifications", "check_team", "check_experience"):
        for entry in results(log, tool):
            if not entry["result"]["met"]:
                failed[entry["args"]["requirement_id"]] = entry
    return failed


def partner_search(number: str, entry: dict) -> tuple[str, dict]:
    missing = [c["certificate"] for c in entry["result"].get("certificates", []) if not c["valid"]]
    return "find_partners", {
        "why": f"We don't meet {number}. See if a partner may cover it.", "requirement_id": number,
        "certifications": missing, "people": entry["args"].get("people", []),
    }


def best_partner(log: list[dict], failed: dict) -> str:
    """The first partner that may cover every gap, or nothing."""
    able = []
    for entry in results(log, "find_partners"):
        able.append({p["partner_id"] for p in entry["result"]["partners"] if p["usable"]})
    if not failed or not able:
        return ""
    return min(set.intersection(*able), default="")


def unclear_requirements(case: dict) -> list[str]:
    return [need["id"] for need in case["requirements"] if not check_for(case, need)]


def can_price(case: dict, log: list[dict], failed: dict, partner: str) -> bool:
    if failed and not partner:
        return False
    return bool(case["requirements"] and read_budget(case) and not unclear_requirements(case))


# ---- The recommendation ----------------------------------------------------

def recommend(case: dict, log: list[dict], failed: dict, partner: str) -> dict:
    unclear = unclear_requirements(case)
    answers = []
    for need in case["requirements"]:
        number = need["id"]
        if number in unclear:
            answers.append({"id": number, "status": "unclear", "reason": "The offline rules can't read this requirement."})
        elif number not in failed:
            answers.append({"id": number, "status": "met", "reason": "Our records show we have this."})
        elif partner:
            answers.append({"id": number, "status": "met_by_partner", "reason": "Our partner covers what we lack."})
        else:
            answers.append({"id": number, "status": "not_met", "reason": "We don't have this, and no partner may cover it."})

    if failed and not partner:
        decision = say_no(failed)
    elif not can_price(case, log, failed, partner):
        decision = ask_questions(unclear)
    else:
        decision = judge_money(case, log, partner)
    return {
        "why": "The checks are finished.", "requirements": answers, "citations": [cite(log, partner)],
        "partner_id": partner, "finance_id": "", "questions": [], **decision,
    }


def say_no(failed: dict) -> dict:
    return {
        "decision": "no_bid",
        "headline": f"Don't bid. We can't meet {' and '.join(failed)}, and it is mandatory.",
        "summary": "We checked our own records and our partners. We can't close the gap for this tender.",
        "risks": ["A bid that misses a mandatory requirement would be excluded."],
        "next_steps": ["Decide whether this ability is worth building for future tenders."],
    }


def ask_questions(unclear: list[str]) -> dict:
    questions = [f"Can you explain requirement {number}?" for number in unclear]
    return {
        "decision": "need_info",
        "headline": "Ask the agency for details before we spend time on this.",
        "summary": "What we know is not enough to check our ability or the cost.",
        "questions": questions or [
            "What is the full scope of work?",
            "Which certificates and experience are mandatory?",
            "How long is the contract, and what team do you expect?",
        ],
        "risks": ["We could price the wrong work."],
        "next_steps": ["Send the questions through Etimad."],
    }


def judge_money(case: dict, log: list[dict], partner: str) -> dict:
    options = [entry["result"] for entry in results(log, "calculate_finances")]
    best = options[0]
    if not best["meets_policy"]:
        for entry in results(log, "compare_delivery_options"):
            options += entry["result"]["options"]
        best = max(options, key=lambda option: option["margin_pct"])
    margins = f"The expected margin is {best['margin_pct']}%, and our minimum is {best['minimum_margin_pct']}%."

    if best["meets_policy"]:
        name = next((p["name"] for p in case["company"]["partners"] if p["id"] == partner), "")
        return {
            "decision": "bid_with_partner" if partner else "bid", "finance_id": best["finance_id"],
            "headline": f"Bid with {name}." if partner else "Bid. We meet every requirement.",
            "summary": f"Every mandatory requirement is covered. {margins}",
            "risks": ["The agency must approve the subcontractor in writing."] if partner else ["The price is based on assumed costs."],
            "next_steps": [f"Agree terms with {name}."] * bool(partner) + ["Reserve the team.", "Prepare the proposal."],
        }

    price = best["price_for_minimum_margin"]
    highest = best["contract_value"] * (1 + settings().max_price_rise_pct / 100)
    if price and price <= highest:
        decision, headline = "revise_price", f"Raise the price to at least SAR {price:,}, or don't bid."
    else:
        decision, headline = "no_bid", "Don't bid. No way of delivering this makes enough profit."
    return {
        "decision": decision, "headline": headline, "finance_id": best["finance_id"],
        "summary": f"We have the skills, but not the profit. {margins}",
        "risks": ["A higher price may lose the tender."],
        "next_steps": ["Review the scope and the price with sales."],
    }


def cite(log: list[dict], partner: str) -> dict:
    """Copy real words from the law. Never write them."""
    if partner:
        law = results(log, "find_partners")[0]["result"]["legal_basis"]
        why = "This limits how much of the work a subcontractor may do."
        limits = [line.strip() for line in law["text"].split("\n") if "%" in line]
        quote = limits[0] if limits else law["text"]
    else:
        law = results(log, "search_regulations")[0]["result"]["articles"][0]
        why = "This rule applies to everyone who takes part."
        quote = " ".join(law["text"].split())
    if len(quote) > 300:
        quote = quote[:300].rsplit(" ", 1)[0]  # stop after a whole word
    return {"article_id": law["article_id"], "quote": quote, "why": why}
