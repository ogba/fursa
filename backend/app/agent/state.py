"""What the agent remembers between its steps.

LangGraph gives this state to every step, and saves it in PostgreSQL after every step.
A step does not change the state itself. It returns the fields that are new.

    evaluation_manager.py   creates the first state with create_initial_state()
    graph.py                reads the state in every step, and updates it

LangGraph saves each field under its name. If you rename a field, evaluations that are already saved
need the same change: see checkpoint_migration.py.
"""

from typing import TypedDict

from ..database import company_store, tender_store
from .tool_evidence import create_empty_evidence


class AgentState(TypedDict):
    """The memory of one evaluation. A TypedDict is a normal dictionary with a fixed list of fields."""

    evaluation_id: str
    execution_mode: str  # "live" (AI model) or "offline" (built-in rules)
    tender_and_company_context: dict  # facts for the built-in rules (see _create_context below)
    conversation_history: list[dict]  # in OpenAI's format: messages, tool calls and tool results
    tool_evidence: dict  # what the tools found (see tool_evidence.py)
    agent_iteration_count: int  # how many times the agent has chosen a next action. There is a limit
    validation_rejection_count: int  # how many times the guardrails refused the answer. There is a limit
    final_recommendation: dict | None  # the accepted answer
    manager_investigation_request: str  # what the manager asked with "look again", until the agent acts on it


def create_initial_state(evaluation_id: str, execution_mode: str, tender_id: str) -> AgentState:
    """The state of a new evaluation: one question, and no evidence yet."""
    tender = tender_store.get_tender(tender_id)
    company = company_store.get_company()
    first_message = f"Should {company['profile']['name']} bid for tender {tender_id}?"
    return {
        "evaluation_id": evaluation_id,
        "execution_mode": execution_mode,
        "tender_and_company_context": _create_context(tender, company),
        "conversation_history": [{"role": "user", "content": first_message}],
        "tool_evidence": create_empty_evidence(),
        "agent_iteration_count": 0,
        "validation_rejection_count": 0,
        "final_recommendation": None,
        "manager_investigation_request": "",
    }


def _create_context(tender: dict, company: dict) -> dict:
    """Facts for the built-in rules, and the id of the tender.

    The AI model does not see this. It has to ask for everything with a tool.
    """
    partner_names_by_id = {}
    for partner in company["partners"]:
        partner_names_by_id[partner["id"]] = partner["name"]

    return {
        "tender_id": tender["id"],
        "document_text": tender["document"],
        "requirements": tender_store.get_requirements(tender),
        "available_people_by_role": _count_available_people(company),
        "partner_names_by_id": partner_names_by_id,
        "known_certificates": company_store.list_known_certificates(),
    }


def _count_available_people(company: dict) -> dict[str, int]:
    """Example: {"AI Engineer": 3, "Project Manager": 0}"""
    available_people_by_role: dict[str, int] = {}
    for employee in company["employees"]:
        role = employee["role"]
        available_people_by_role.setdefault(role, 0)  # a job where nobody is free must be in the list too
        if employee["available"]:
            available_people_by_role[role] += 1
    return available_people_by_role
