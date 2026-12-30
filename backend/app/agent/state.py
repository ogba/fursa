"""What the agent remembers between its steps.

LangGraph gives this state to every step, and saves it in PostgreSQL after every step.
A step does not change the state itself. It returns the fields that are new.

Keep the names of the fields: saved runs use them, so a new name would break old runs.
"""

from typing import TypedDict

from ..database import company_store, tender_store
from . import notebook


class AgentState(TypedDict):
    run_id: str
    mode: str  # "live" (AI model) or "offline" (built-in rules)
    case: dict  # facts for the built-in rules: the tender, our free people, our partners
    items: list[dict]  # the conversation, in OpenAI's format: messages, tool calls and tool results
    book: dict  # the notebook: what the tools found (see notebook.py)
    turns: int  # how many times the agent has thought. There is a limit
    returns: int  # how many times the guardrails refused the answer. There is a limit
    result: dict | None  # the accepted answer
    question: str  # what the person asked with "look again", until the agent has acted on it


def create_start_state(run_id: str, mode: str, tender_id: str) -> AgentState:
    """The state of a new run: one question, and an empty notebook."""
    tender = tender_store.get_tender(tender_id)
    company = company_store.get_company()

    case = {
        "tender_id": tender_id,
        "document": tender["document"],
        "requirements": tender_store.get_requirements(tender),
        "free_people": _count_free_people(company),
        "partner_names": {partner["id"]: partner["name"] for partner in company["partners"]},
        "known_certificates": company_store.known_certificates(),
    }
    first_message = f"Should {company['profile']['name']} bid for tender {tender_id}?"
    return {
        "run_id": run_id,
        "mode": mode,
        "case": case,
        "items": [{"role": "user", "content": first_message}],
        "book": notebook.new_notebook(),
        "turns": 0,
        "returns": 0,
        "result": None,
        "question": "",
    }


def _count_free_people(company: dict) -> dict[str, int]:
    """Example: {"AI Engineer": 3, "Project Manager": 0}"""
    free_people: dict[str, int] = {}
    for person in company["employees"]:
        role = person["role"]
        free_people.setdefault(role, 0)
        if person["available"]:
            free_people[role] += 1
    return free_people
