"""What the agent can do: 10 tools. Each tool is a plain Python function.

A tool only reads, calculates, or notes a requirement. No tool can send a bid, write to anyone or
change company data.

The text in quotes under each function name (the docstring) is sent to the AI model. The model
reads it to choose a tool, so it is a part of the prompt. Notes for programmers are # comments.

To add a tool:  1. write the function here   2. register it in server.py
A wrong input raises a ValueError with a clear sentence. The agent reads it and tries again.

The inputs come from the AI model. Only tender_id comes from the app (see client.py).
The result goes back to the model, and into the evidence (agent/tool_evidence.py).
"""

from datetime import date

from ..config import settings
from ..database import company_store, tender_store
from ..database.company_store import names_match
from ..finance.cost_calculator import calculate_cost
from ..prediction import win_model
from ..rag import rulebook
from .tool_inputs import (
    ContractValue,
    PartnerId,
    RequirementId,
    RequirementQuotes,
    RoleCount,
    RoleMonths,
    RuleQuestion,
    TenderId,
)

MAXIMUM_REQUIREMENTS = 8


# ---- Read the tender and the rules ------------------------------------------------


def read_tender(tender_id: TenderId) -> dict:
    """Read the full tender document, its mandatory requirements, and the words our company records use. Start here."""
    tender = tender_store.get_tender(tender_id)
    company = company_store.get_company()

    # The other tools find only exact names. So we tell the agent which names our records use
    skills_by_role: dict[str, set] = {}
    for employee in company["employees"]:
        role = employee["role"]
        skills_by_role.setdefault(role, set())  # a set keeps each skill only once
        skills_by_role[role].update(employee["skills"])
    sorted_skills_by_role = {}
    for role, skills in skills_by_role.items():
        sorted_skills_by_role[role] = sorted(skills)

    project_fields = set()
    for project in company["projects"]:
        project_fields.update(project["fields"])

    return {
        "title": tender["title"],
        "agency": tender["agency"],
        "closing": tender["closing"],
        "document": tender["document"].replace("\f", "\n"),  # \f marks a new page. The agent does not need it
        "requirements": tender_store.get_requirements(tender),
        "our_records": {
            "jobs_and_skills": sorted_skills_by_role,
            "project_fields": sorted(project_fields),
            "certificates_we_or_partners_have": company_store.list_known_certificates(),
        },
    }


def note_requirements(tender_id: TenderId, quotes: RequirementQuotes) -> dict:
    """List what the bidder must have, when read_tender finds no requirements. Each passage gets a number: M1, M2..."""
    # The store also checks that every quote is really in the document
    if not quotes or len(quotes) > MAXIMUM_REQUIREMENTS:
        raise ValueError("Choose between 1 and 8 requirements, the most important ones.")
    return {"requirements": tender_store.save_noted_requirements(tender_id, quotes)}


def search_rules(query: RuleQuestion) -> dict:
    """Search the procurement rulebook for the rules that matter."""
    # The search is in rag/rulebook.py. The agent gets only the fields that it needs
    rules = []
    for rule in rulebook.search_rulebook(query):
        rules.append(
            {"rule_id": rule["id"], "title": rule["title"], "title_ar": rule["title_ar"], "text": rule["text"]}
        )
    return {"rules": rules}


# ---- Check one requirement against our company ----------------------------------------


def check_certificates(tender_id: TenderId, requirement_id: RequirementId, certificates: list[str]) -> dict:
    """Check if our company holds the certificates or licences one requirement asks for."""
    _get_requirement_text(tender_id, requirement_id)  # an error, if there is no such requirement
    if not certificates:
        raise ValueError("Name at least one certificate.")

    our_certificates = company_store.get_company()["certifications"]
    check_results = []
    every_certificate_is_valid = True
    for wanted_certificate in certificates:
        # Step 1: Look for it in our list. None means: we don't have it
        valid_until = None
        for our_certificate in our_certificates:
            if names_match(our_certificate["name"], wanted_certificate):
                valid_until = our_certificate["valid_until"]
                break

        # Step 2: It must still be valid today
        is_valid = valid_until is not None and date.fromisoformat(valid_until) >= date.today()
        check_results.append({"certificate": wanted_certificate, "valid_until": valid_until, "valid": is_valid})
        if not is_valid:
            every_certificate_is_valid = False
    return {"met": every_certificate_is_valid, "certificates": check_results}


def check_team(tender_id: TenderId, requirement_id: RequirementId, people: list[RoleCount]) -> dict:
    """Check if enough of our people are free for one requirement."""
    _get_requirement_text(tender_id, requirement_id)  # an error, if there is no such requirement
    check_results = []
    enough_people = len(people) > 0  # a check of nobody proves nothing
    for needed_role in people:
        available_names = company_store.list_names_of_available_people(needed_role.role)
        check_results.append(
            {
                "role": needed_role.role,
                "needed": needed_role.people,
                "free": len(available_names),
                "names": available_names[: needed_role.people],
            }
        )
        if len(available_names) < needed_role.people:
            enough_people = False
    return {"met": enough_people, "roles": check_results}


def check_projects(tender_id: TenderId, requirement_id: RequirementId, field: str, projects_needed: int) -> dict:
    """Check our finished projects in a field, for one requirement."""
    _get_requirement_text(tender_id, requirement_id)  # an error, if there is no such requirement
    if not field.strip():
        raise ValueError("Name the field of work.")
    similar_projects = _finished_projects_in(field.strip())
    project_summaries = []
    for project in similar_projects:
        project_summaries.append({"name": project["name"], "year": project["year"]})
    return {
        "met": len(similar_projects) >= projects_needed,
        "field": field,
        "needed": projects_needed,
        "projects": project_summaries,
    }


# ---- Look for a partner ----------------------------------------------------------------


def find_partner(
    tender_id: TenderId, requirement_id: RequirementId, certificates: list[str], people: list[RoleCount]
) -> dict:
    """Look for a partner that covers a requirement we don't meet, and check that the rules allow its share."""
    # Step 1: Some requirements must be met by us, for example "the bidder itself must hold..."
    requirement_text = _get_requirement_text(tender_id, requirement_id).lower()
    bidder_must_hold_it = False
    for phrase in settings().bidder_only_phrases.lower().split(","):
        if phrase in requirement_text:
            bidder_must_hold_it = True

    # Step 2: Look for partners that have what we miss
    share_limit_pct = settings().partner_limit_pct
    something_is_missing = bool(certificates or people)
    check_results = []
    for partner in company_store.get_company()["partners"]:
        covers_the_gap = _partner_has_certificates(partner, certificates) and _partner_has_people(partner, people)
        if not something_is_missing or not covers_the_gap:
            continue

        # Step 3: Check that the partner is free, and that the rules allow its share of the work
        share_allowed = partner["share_pct"] <= share_limit_pct
        check_results.append(
            {
                "partner_id": partner["id"],
                "name": partner["name"],
                "share_pct": partner["share_pct"],
                "available": partner["available"],
                "share_allowed": share_allowed,
                "usable": partner["available"] and share_allowed and not bidder_must_hold_it,
            }
        )
    return {
        "partners": check_results,
        "share_limit_pct": share_limit_pct,
        "rule_id": settings().partner_rule,
        "bidder_must_hold_it": bidder_must_hold_it,
    }


# ---- Money and the chance to win ---------------------------------------------------------


def calculate_profit(
    tender_id: TenderId,
    team: list[RoleMonths],
    contract_value: ContractValue,
    other_costs: float,
    partner_id: PartnerId,
) -> dict:
    """Work out cost, profit and margin with our standard team. Leave out people that a partner supplies."""
    # The arithmetic is in finance/cost_calculator.py. The first way to deliver is our standard team
    standard_option = company_store.get_company()["finance"]["delivery_options"][0]
    team_as_dicts = _convert_to_dicts(team)
    return calculate_cost(tender_id, team_as_dicts, contract_value, other_costs, partner_id, standard_option)


def compare_ways_to_deliver(
    tender_id: TenderId,
    team: list[RoleMonths],
    contract_value: ContractValue,
    other_costs: float,
    partner_id: PartnerId,
) -> dict:
    """Try every way to deliver the work, to see which one gives the best profit. Use it when the margin is too low."""
    # The same calculation once for each way: only the cost of the team changes
    team_as_dicts = _convert_to_dicts(team)
    calculations = []
    for delivery_option in company_store.get_company()["finance"]["delivery_options"]:
        calculation = calculate_cost(tender_id, team_as_dicts, contract_value, other_costs, partner_id, delivery_option)
        calculations.append(calculation)
    return {"ways": calculations}


def predict_win_chance(tender_id: TenderId, contract_value: float, margin_pct: float, with_partner: bool) -> dict:
    """Ask the prediction model how likely we are to win. It learned from our past bids. Use it after the profit is known."""
    # The model is in prediction/win_model.py. We look up the field and our experience ourselves
    field = tender_store.get_tender(tender_id)["field"]
    similar_project_count = len(_finished_projects_in(field))
    return win_model.predict_win_chance(field, contract_value, similar_project_count, margin_pct, with_partner)


# ---- Small helpers. These are not tools: the agent can't see them -----------------------------


def _get_requirement_text(tender_id: str, requirement_id: str) -> str:
    """The text of one requirement. A wrong number gives an error that lists the right ones."""
    tender = tender_store.get_tender(tender_id)
    text_by_id = {}
    for requirement in tender_store.get_requirements(tender):
        text_by_id[requirement["id"]] = requirement["text"]

    if requirement_id not in text_by_id:
        raise ValueError(f"There is no requirement {requirement_id}. This tender has: {', '.join(text_by_id)}.")
    return text_by_id[requirement_id]


def _convert_to_dicts(team: list[RoleMonths]) -> list[dict]:
    """The calculator works with plain dictionaries: [{"role": "AI Engineer", "people": 2, "months": 6}]"""
    team_as_dicts = []
    for team_member in team:
        team_as_dicts.append(team_member.model_dump())
    return team_as_dicts


def _finished_projects_in(field: str) -> list[dict]:
    """Our finished projects with this word in one of their fields. "AI" also finds "Generative AI"."""
    similar_projects = []
    for project in company_store.get_company()["projects"]:
        is_similar = False
        for project_field in project["fields"]:
            if field.lower() in project_field.lower():
                is_similar = True
        if project["completed"] and is_similar:
            similar_projects.append(project)
    return similar_projects


def _partner_has_certificates(partner: dict, certificates: list[str]) -> bool:
    """Does the partner have every certificate that we are missing?"""
    for wanted_certificate in certificates:
        partner_has_it = False
        for partner_certificate in partner["certifications"]:
            if names_match(partner_certificate, wanted_certificate):
                partner_has_it = True
        if not partner_has_it:
            return False
    return True


def _partner_has_people(partner: dict, people: list[RoleCount]) -> bool:
    """Does the partner have the people that we are missing?"""
    for needed_role in people:
        our_people = company_store.list_names_of_available_people(needed_role.role)
        missing_people = needed_role.people - len(our_people)
        offered_people = 0
        for role, people_count in partner["team"].items():
            if names_match(role, needed_role.role.rstrip("s")):
                offered_people += people_count
        if offered_people < missing_people:
            return False
    return True
