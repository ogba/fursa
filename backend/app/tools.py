"""What the agent can do.

Each tool is a plain function: (case, ledger, arguments) -> result. The case is
frozen input. The ledger is the agent's notebook: what was checked and what came
back. The final recommendation is compared with the ledger, not taken on trust.

No tool can submit a bid, send a message or change company data.
"""

from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from . import ml, rag
from .config import settings


class Args(BaseModel):
    model_config = ConfigDict(extra="forbid")
    why: str = Field(description="One short, plain sentence for the person watching: why you are taking this step.")


class RoleCount(BaseModel):
    model_config = ConfigDict(extra="forbid")
    role: str
    people: int = Field(description="Number of people, 1 to 100")


class RoleMonths(RoleCount):
    months: float


class ReadTender(Args):
    """Read the public listing, any requirement documents, and which procurement law applies. Start here."""


class PredictFit(Args):
    """Run the trained model: how likely is this tender in a sector our company works in?"""


class SearchRegulations(Args):
    """Search the Saudi procurement law and regulations that apply to this tender. Works in Arabic and English."""
    query: str


class CheckCertifications(Args):
    """Check whether our company holds the certificates or licences one requirement asks for."""
    requirement_id: str
    certifications: list[str]


class CheckTeam(Args):
    """Check whether enough of our people are free for one requirement."""
    requirement_id: str
    people: list[RoleCount]


class CheckExperience(Args):
    """Check our completed projects in a field, for one requirement."""
    requirement_id: str
    field: str
    projects_needed: int


class FindPartners(Args):
    """Look for a partner that covers a requirement we don't meet, and check the legal limit on its share."""
    requirement_id: str
    certifications: list[str]
    people: list[RoleCount]


class CalculateFinances(Args):
    """Work out cost, profit and margin with company policy. Leave out people a partner supplies. Use partner_id "" for no partner."""
    contract_value: float
    team: list[RoleMonths]
    other_costs: float
    partner_id: str
    delivery_option: str = Field(description='"standard" unless you are trying another option')


class CompareDeliveryOptions(Args):
    """Try every delivery option in company policy and find the lowest price that meets the minimum margin."""
    contract_value: float
    team: list[RoleMonths]
    other_costs: float
    partner_id: str


class RequirementAnswer(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str
    status: Literal["met", "met_by_partner", "not_met", "unclear"]
    reason: str


class Citation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    article_id: str
    quote: str = Field(description="Words copied exactly from the article, in its original language.")
    why: str


class SubmitRecommendation(Args):
    """Hand in the finished recommendation, on its own. It is checked against your tool results and returned if something does not hold up."""
    decision: Literal["bid", "bid_with_partner", "revise_price", "no_bid", "need_info"]
    headline: str = Field(description="One plain sentence a manager can act on.")
    summary: str = Field(description="Two to four short sentences with the main reasons.")
    requirements: list[RequirementAnswer]
    citations: list[Citation]
    finance_id: str = Field(description='The calculation this rests on, such as F1, or "" if there is none.')
    partner_id: str = Field(description='The chosen partner, or "".')
    risks: list[str]
    questions: list[str] = Field(description="Questions to send to the agency. Needed for need_info.")
    next_steps: list[str]


def _same(a: str, b: str) -> bool:
    a, b = a.lower().strip(), b.lower().strip()
    return bool(a and b) and (a in b or b in a)


def _requirement(case: dict, requirement_id: str) -> None:
    known = [r["id"] for r in case["requirements"]]
    if requirement_id not in known:
        raise ValueError(f"There is no requirement {requirement_id}. This tender has: {', '.join(known) or 'none'}.")


def _record(ledger: dict, requirement_id: str, ok: bool, detail: str) -> None:
    """One requirement can need several checks. It is met only when all of them pass."""
    ledger["checks"].setdefault(requirement_id, []).append({"ok": ok, "detail": detail})


def read_tender(case: dict, ledger: dict, args: ReadTender) -> dict:
    regime = case["regime"]
    return {
        "listing": case["tender"],
        "documents": case["documents"] or "No requirement documents are available. Only the public listing is known.",
        "requirement_ids": [r["id"] for r in case["requirements"]],
        "law": {
            "applies": "2019 Law (Royal Decree M/128)" if regime == "2019" else "2026 Law (Royal Decree M/76)",
            "why": f"Published {case['tender']['published']}. The 2026 law starts on {settings().law_2026_start}, "
                   "and tenders published before that stay under the 2019 law (Royal Decree M/76, clause 3).",
        },
    }


def predict_fit(case: dict, ledger: dict, args: PredictFit) -> dict:
    tender, sectors = case["tender"], case["company"]["profile"]["sectors"]
    chances = ml.predict([tender["title"]], [tender["agency"]])[0]
    ledger["fit"] = ml.fit(chances, sectors)
    return {
        "fit_with_our_sectors": ledger["fit"], "most_likely_sectors": ml.top(chances),
        "agency_chose": tender["sector"], "our_sectors": sectors, "model": ml.VERSION,
    }


def search_regulations(case: dict, ledger: dict, args: SearchRegulations) -> dict:
    hits = rag.search(args.query, case["regime"])
    ledger["articles"] = sorted({*ledger["articles"], *(h["id"] for h in hits)})
    return {"articles": [
        {"article_id": h["id"], "source": f"{h['name']}, article {h['number']}", "text": h["text"], "english": h["text_en"], "url": h["url"]}
        for h in hits
    ]}


def check_certifications(case: dict, ledger: dict, args: CheckCertifications) -> dict:
    _requirement(case, args.requirement_id)
    if not args.certifications:
        raise ValueError("Name at least one certificate.")
    today, rows = date.today(), []
    for wanted in args.certifications:
        held = next((c for c in case["company"]["certifications"] if _same(c["name"], wanted)), None)
        valid = bool(held) and date.fromisoformat(held["valid_until"]) >= today
        rows.append({"certificate": wanted, "held": bool(held), "valid": valid, "valid_until": held["valid_until"] if held else None})
    missing = [r["certificate"] for r in rows if not r["valid"]]
    _record(ledger, args.requirement_id, not missing, f"Missing: {', '.join(missing)}" if missing else "All held and valid")
    return {"met": not missing, "certificates": rows}


def _free(case: dict, role: str) -> list[str]:
    return [e["name"] for e in case["company"]["employees"] if e["available"] and _same(e["role"], role.rstrip("s"))]


def check_team(case: dict, ledger: dict, args: CheckTeam) -> dict:
    _requirement(case, args.requirement_id)
    rows = []
    for need in args.people:
        free = _free(case, need.role)
        rows.append({"role": need.role, "needed": need.people, "free": len(free), "names": free[:need.people], "short_by": max(0, need.people - len(free))})
    short = [f"{r['short_by']} {r['role']}" for r in rows if r["short_by"]]
    ok = bool(rows) and not short
    _record(ledger, args.requirement_id, ok, f"Short by {', '.join(short)}" if short else "Enough people are free")
    return {"met": ok, "roles": rows}


def check_experience(case: dict, ledger: dict, args: CheckExperience) -> dict:
    _requirement(case, args.requirement_id)
    if not args.field.strip():
        raise ValueError("Name the field of work.")
    # "AI" also counts generative AI projects, but "generative AI" does not count every AI project.
    found = [p for p in case["company"]["projects"] if p["completed"] and any(args.field.lower().strip() in f.lower() for f in p["fields"])]
    ok = len(found) >= args.projects_needed
    _record(ledger, args.requirement_id, ok, f"Completed projects in {args.field}: {len(found)}, needed: {args.projects_needed}")
    return {"met": ok, "needed": args.projects_needed, "projects": [{"name": p["name"], "year": p["year"]} for p in found]}


def find_partners(case: dict, ledger: dict, args: FindPartners) -> dict:
    _requirement(case, args.requirement_id)
    limit, article_id = settings().subcontract_rule(case["regime"])
    rows = []
    text = next(r["text"] for r in case["requirements"] if r["id"] == args.requirement_id).lower()
    bidder_only = any(phrase in text for phrase in settings().bidder_only_phrases.lower().split(","))
    for partner in case["company"]["partners"]:
        certified = all(any(_same(c, w) for c in partner["certifications"]) for w in args.certifications)
        gaps = {n.role: max(0, n.people - len(_free(case, n.role))) for n in args.people}
        staffed = all(sum(v for r, v in partner["team"].items() if _same(r, role.rstrip("s"))) >= gap for role, gap in gaps.items())
        if not (certified and staffed and (args.certifications or args.people)):
            continue
        within = partner["share_pct"] <= limit
        usable = partner["available"] and within and not bidder_only
        rows.append({
            "partner_id": partner["id"], "name": partner["name"], "share_pct": partner["share_pct"],
            "available": partner["available"], "within_legal_limit": within, "usable": usable, "note": partner["note"],
        })
        if usable:
            covered = ledger["partners"].setdefault(partner["id"], [])
            if args.requirement_id not in covered:
                covered.append(args.requirement_id)
    ledger["articles"] = sorted({*ledger["articles"], article_id})
    article = rag.articles()[article_id]
    return {
        "partners": rows,
        "legal_limit_pct": limit,
        "legal_basis": {"article_id": article_id, "source": f"{article['name']}, article {article['number']}", "text": article["text"]},
        "partner_allowed_for_this_requirement": not bidder_only,
        "also_needed": "Written approval from the agency before subcontracting.",
    }


def _finance(case: dict, args, option_id: str) -> dict:
    policy = case["company"]["finance"]
    option = next((o for o in policy["delivery_options"] if o["id"] == option_id), None)
    if not option:
        raise ValueError(f"Delivery options are: {', '.join(o['id'] for o in policy['delivery_options'])}.")
    if args.contract_value <= 0 or args.other_costs < 0:
        raise ValueError("The contract value must be above zero and other costs can't be negative.")
    partner = None
    if args.partner_id:
        partner = next((p for p in case["company"]["partners"] if p["id"] == args.partner_id), None)
        if not partner:
            raise ValueError(f"There is no partner {args.partner_id}.")
    raise_by, labour = 1 + policy["cost_increase_pct"] / 100, 0.0
    for need in args.team:
        rates = [e["monthly_cost"] for e in case["company"]["employees"] if _same(e["role"], need.role.rstrip("s"))]
        if not rates:
            raise ValueError(f"We have no {need.role} to take a cost from. If a partner supplies them, leave them out of the team.")
        labour += sum(rates) / len(rates) * need.people * need.months
    labour *= option["labour_factor"] * raise_by
    other = args.other_costs * raise_by
    overhead = labour * policy["overhead_pct"] / 100
    contingency = (labour + other) * policy["contingency_pct"] / 100
    fixed = labour + other + overhead + contingency
    share = (partner["share_pct"] if partner else 0) / 100
    by_value = share + policy["guarantee_pct"] / 100  # costs that grow with the price
    cost = fixed + args.contract_value * by_value
    profit = args.contract_value - cost
    margin, floor = profit / args.contract_value * 100, policy["min_margin_pct"]
    room = 1 - by_value - floor / 100
    return {
        "delivery_option": option["id"], "delivery_name": option["name"], "partner_id": args.partner_id,
        "contract_value": round(args.contract_value), "labour": round(labour), "other_costs": round(other),
        "overhead": round(overhead), "contingency": round(contingency), "partner_cost": round(args.contract_value * share),
        "guarantee_cost": round(args.contract_value * policy["guarantee_pct"] / 100), "total_cost": round(cost),
        "profit": round(profit), "margin_pct": round(margin, 1), "minimum_margin_pct": floor,
        "meets_policy": margin >= floor, "price_for_minimum_margin": round(fixed / room) if room > 0 else None,
    }


def _keep(ledger: dict, result: dict) -> dict:
    result = {"finance_id": f"F{len(ledger['finances']) + 1}", **result}
    ledger["finances"][result["finance_id"]] = result
    return result


def calculate_finances(case: dict, ledger: dict, args: CalculateFinances) -> dict:
    return _keep(ledger, _finance(case, args, args.delivery_option))


def compare_delivery_options(case: dict, ledger: dict, args: CompareDeliveryOptions) -> dict:
    results = [_keep(ledger, _finance(case, args, o["id"])) for o in case["company"]["finance"]["delivery_options"]]
    best = max(results, key=lambda r: r["margin_pct"])
    ledger["compared"] = True
    return {"options": results, "best": best["finance_id"], "any_meets_policy": any(r["meets_policy"] for r in results)}


TOOLS = {
    "read_tender": (ReadTender, read_tender),
    "predict_fit": (PredictFit, predict_fit),
    "search_regulations": (SearchRegulations, search_regulations),
    "check_certifications": (CheckCertifications, check_certifications),
    "check_team": (CheckTeam, check_team),
    "check_experience": (CheckExperience, check_experience),
    "find_partners": (FindPartners, find_partners),
    "calculate_finances": (CalculateFinances, calculate_finances),
    "compare_delivery_options": (CompareDeliveryOptions, compare_delivery_options),
}


def new_ledger() -> dict:
    return {"log": [], "checks": {}, "partners": {}, "finances": {}, "articles": [], "fit": None, "compared": False}


def _strict(schema: dict) -> dict:
    """OpenAI strict mode wants every field required and no defaults or titles."""
    def clean(node):
        if isinstance(node, list):
            return [clean(n) for n in node]
        if not isinstance(node, dict):
            return node
        if "$ref" in node:
            return clean(schema["$defs"][node["$ref"].split("/")[-1]])
        node = {k: clean(v) for k, v in node.items() if k not in ("$defs", "default") and not (k == "title" and isinstance(v, str))}
        if node.get("type") == "object":
            node["required"] = list(node.get("properties", {}))
            node["additionalProperties"] = False
        return node
    return clean(schema)


def specs() -> list[dict]:
    models = {name: model for name, (model, _) in TOOLS.items()} | {"submit_recommendation": SubmitRecommendation}
    out = []
    for name, model in models.items():
        schema = _strict(model.model_json_schema())
        out.append({"type": "function", "name": name, "description": schema.pop("description", ""), "parameters": schema, "strict": True})
    return out
