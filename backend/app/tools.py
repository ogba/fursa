"""What the agent can do. Each tool is a small Python function.

The MCP server (mcp_server.py) offers these functions to the agent. A tool only reads,
calculates, or notes a requirement. No tool can send a bid, write to anyone or change company data.
"""

from datetime import date
from typing import Annotated

from pydantic import BaseModel, Field

from . import predict, rag, store
from .config import settings

TenderId = Annotated[str, Field(description="The tender, such as T-101")]
RequirementId = Annotated[str, Field(description="The requirement, such as M2")]
PartnerId = Annotated[str, Field(description='The partner, such as R1, or "" for no partner')]


ContractValue = Annotated[float, Field(description="In SAR, as the document gives it. 0 if the document gives none: then we work out our own price")]


class RoleCount(BaseModel):
    role: str
    people: int = Field(description="Number of people")


class RoleMonths(RoleCount):
    months: float


def _same(a: str, b: str) -> bool:
    a, b = a.lower().strip(), b.lower().strip()
    return bool(a and b) and (a in b or b in a)


def _free(role: str) -> list[str]:
    return [e["name"] for e in store.company()["employees"] if e["available"] and _same(e["role"], role.rstrip("s"))]


def _requirement(tender_id: str, requirement_id: str) -> str:
    known = {r["id"]: r["text"] for r in store.requirements(store.tender(tender_id))}
    if requirement_id not in known:
        raise ValueError(f"There is no requirement {requirement_id}. This tender has: {', '.join(known)}.")
    return known[requirement_id]


def read_tender(tender_id: TenderId) -> dict:
    """Read the full tender document, its mandatory requirements, and the words our company records use. Start here."""
    tender, company = store.tender(tender_id), store.company()
    skills: dict[str, set] = {}
    for person in company["employees"]:
        skills.setdefault(person["role"], set()).update(person["skills"])
    return {"title": tender["title"], "agency": tender["agency"], "closing": tender["closing"], "document": tender["document"].replace("\f", "\n"),
            "requirement_ids": [r["id"] for r in store.requirements(tender)],
            "our_records": {"jobs_and_skills": {role: sorted(known) for role, known in skills.items()},
                            "project_fields": sorted({f for p in company["projects"] for f in p["fields"]}),
                            "certificates_we_or_partners_have": sorted({c["name"] for c in company["certifications"]} | {c for p in company["partners"] for c in p["certifications"]})}}


def note_requirements(tender_id: TenderId, quotes: Annotated[list[str], Field(description="3 to 8 passages, each copied word for word from one place in the document, at most 50 words")]) -> dict:
    """List what the bidder must have, when the document does not number its requirements (requirement_ids is empty). Each passage gets a number: M1, M2..."""
    if not 1 <= len(quotes) <= 8:
        raise ValueError("Choose between 1 and 8 requirements, the most important ones.")
    return {"requirements": store.note_requirements(tender_id, quotes)}


def search_rules(query: Annotated[str, Field(description="A short question, in English or Arabic")]) -> dict:
    """Search the procurement rulebook for the rules that matter."""
    return {"rules": [{"rule_id": r["id"], "title": r["title"], "title_ar": r["title_ar"], "text": r["text"]} for r in rag.search(query)]}


def check_certificates(tender_id: TenderId, requirement_id: RequirementId, certificates: list[str]) -> dict:
    """Check if our company holds the certificates or licences one requirement asks for."""
    _requirement(tender_id, requirement_id)
    if not certificates:
        raise ValueError("Name at least one certificate.")
    rows = []
    for wanted in certificates:
        held = next((c for c in store.company()["certifications"] if _same(c["name"], wanted)), None)
        rows.append({"certificate": wanted, "valid_until": held["valid_until"] if held else None,
                     "valid": bool(held) and date.fromisoformat(held["valid_until"]) >= date.today()})
    return {"met": all(r["valid"] for r in rows), "certificates": rows}


def check_team(tender_id: TenderId, requirement_id: RequirementId, people: list[RoleCount]) -> dict:
    """Check if enough of our people are free for one requirement."""
    _requirement(tender_id, requirement_id)
    rows = [{"role": p.role, "needed": p.people, "free": len(_free(p.role)), "names": _free(p.role)[:p.people]} for p in people]
    return {"met": bool(rows) and all(r["free"] >= r["needed"] for r in rows), "roles": rows}


def check_projects(tender_id: TenderId, requirement_id: RequirementId, field: str, projects_needed: int) -> dict:
    """Check our finished projects in a field, for one requirement."""
    _requirement(tender_id, requirement_id)
    if not field.strip():
        raise ValueError("Name the field of work.")
    found = [p for p in store.company()["projects"] if p["completed"] and any(field.lower().strip() in f.lower() for f in p["fields"])]
    return {"met": len(found) >= projects_needed, "field": field, "needed": projects_needed, "projects": [{"name": p["name"], "year": p["year"]} for p in found]}


def find_partner(tender_id: TenderId, requirement_id: RequirementId, certificates: list[str], people: list[RoleCount]) -> dict:
    """Look for a partner that covers a requirement we don't meet, and check that the rules allow its share."""
    text, limit = _requirement(tender_id, requirement_id).lower(), settings().partner_limit_pct
    bidder_only = any(phrase in text for phrase in settings().bidder_only_phrases.lower().split(","))
    rows = []
    for partner in store.company()["partners"]:
        certified = all(any(_same(c, w) for c in partner["certifications"]) for w in certificates)
        staffed = all(sum(n for role, n in partner["team"].items() if _same(role, p.role.rstrip("s"))) >= max(0, p.people - len(_free(p.role))) for p in people)
        if not (certified and staffed and (certificates or people)):
            continue
        allowed = partner["share_pct"] <= limit
        rows.append({"partner_id": partner["id"], "name": partner["name"], "share_pct": partner["share_pct"], "available": partner["available"],
                     "share_allowed": allowed, "usable": partner["available"] and allowed and not bidder_only})
    return {"partners": rows, "share_limit_pct": limit, "rule_id": settings().partner_rule, "bidder_must_hold_it": bidder_only}


def _price_known(tender_id: str, value: float) -> None:
    """A model must not invent a budget. A price comes from the document, or we work out our own."""
    text = store.tender(tender_id)["document"]
    given = store.contract(text)["value"]
    if value == 0 and given:
        raise ValueError(f"The document gives a contract value: SAR {given:,}. Use it.")
    if value > 0 and not given and not any(form in text for form in (f"{value:,.0f}", f"{value:.0f}", f"{value / 1e6:g} million")):
        raise ValueError("This contract value is not in the document. Use 0, and I work out our price.")


def _cost(tender_id: str, team: list[RoleMonths], contract_value: float, other_costs: float, partner_id: str, option_id: str) -> dict:
    store.tender(tender_id)
    company = store.company()
    policy = company["finance"]
    option = next((o for o in policy["delivery_options"] if o["id"] == option_id), None)
    if not option:
        raise ValueError(f"The ways to deliver are: {', '.join(o['id'] for o in policy['delivery_options'])}.")
    if contract_value < 0 or other_costs < 0:
        raise ValueError("The contract value and other costs can't be negative.")
    _price_known(tender_id, contract_value)
    if not team:
        raise ValueError("Name the people who do the work.")
    partner = next((p for p in company["partners"] if p["id"] == partner_id), None)
    if partner_id and not partner:
        raise ValueError(f"There is no partner {partner_id}.")
    labour = 0.0
    for need in team:
        rates = [e["monthly_cost"] for e in company["employees"] if _same(e["role"], need.role.rstrip("s"))]
        if not rates:
            raise ValueError(f"We have no {need.role} to take a cost from. If a partner supplies them, leave them out of the team.")
        labour += sum(rates) / len(rates) * need.people * need.months
    labour *= option["labour_factor"]
    overhead, reserve = labour * policy["overhead_pct"] / 100, (labour + other_costs) * policy["contingency_pct"] / 100
    fixed = labour + other_costs + overhead + reserve
    share, guarantee = (partner["share_pct"] if partner else 0) / 100, policy["guarantee_pct"] / 100
    our_price = contract_value == 0
    if our_price:
        contract_value = fixed / (1 - share - guarantee - settings().target_margin_pct / 100)
    total = fixed + contract_value * (share + guarantee)
    margin, minimum = (contract_value - total) / contract_value * 100, policy["min_margin_pct"]
    room = 1 - share - guarantee - minimum / 100
    return {
        "our_price": our_price, "team": [need.model_dump() for need in team], "delivery_option": option["id"], "delivery_name": option["name"], "partner_id": partner_id,
        "contract_value": round(contract_value), "team_cost": round(labour), "other_costs": round(other_costs), "overhead": round(overhead),
        "reserve": round(reserve), "partner_cost": round(contract_value * share), "guarantee": round(contract_value * guarantee),
        "total_cost": round(total), "profit": round(contract_value - total), "margin_pct": round(margin, 1), "minimum_margin_pct": minimum,
        "good_enough": margin >= minimum, "lowest_good_price": round(fixed / room) if room > 0 else None,
    }


def calculate_profit(tender_id: TenderId, team: list[RoleMonths], contract_value: ContractValue, other_costs: float, partner_id: PartnerId) -> dict:
    """Work out cost, profit and margin with our standard team. Leave out people that a partner supplies."""
    return _cost(tender_id, team, contract_value, other_costs, partner_id, "standard")


def compare_ways_to_deliver(tender_id: TenderId, team: list[RoleMonths], contract_value: ContractValue, other_costs: float, partner_id: PartnerId) -> dict:
    """Try every way to deliver the work, to see which one gives the best profit. Use it when the margin is too low."""
    ways = store.company()["finance"]["delivery_options"]
    return {"ways": [_cost(tender_id, team, contract_value, other_costs, partner_id, way["id"]) for way in ways]}


def predict_win_chance(tender_id: TenderId, contract_value: float, margin_pct: float, with_partner: bool) -> dict:
    """Ask the prediction model how likely we are to win. It learned from our past bids. Use it after the profit is known."""
    tender, projects = store.tender(tender_id), store.company()["projects"]
    similar = sum(p["completed"] and any(tender["field"].lower() in f.lower() for f in p["fields"]) for p in projects)
    return predict.win_chance(tender["field"], contract_value, similar, margin_pct, with_partner)


ALL = [read_tender, note_requirements, search_rules, check_certificates, check_team, check_projects, find_partner, calculate_profit, compare_ways_to_deliver, predict_win_chance]
