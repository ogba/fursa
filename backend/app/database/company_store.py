"""Read and change our company: people, projects, certificates, partners and money rules.

The tools read it to check requirements. The company page changes it.
The company starts as data/company.json, and then lives in PostgreSQL.
"""

from .tables import COMPANY_ID, Record, open_session


def get_company() -> dict:
    with open_session() as session:
        return session.get(Record, COMPANY_ID).data


def names_match(first: str, second: str) -> bool:
    """Compare two names loosely: one may be a part of the other.

    >>> names_match("ISO 27001", "iso 27001 certificate")
    True
    >>> names_match("Cloud Engineer", "Doctor")
    False
    """
    first = first.lower().strip()
    second = second.lower().strip()
    if not first or not second:
        return False
    return first in second or second in first


def employees_with_role(role: str) -> list[dict]:
    """Our people with this job. "AI Engineers" also finds "AI Engineer"."""
    singular_role = role.rstrip("s")
    return [person for person in get_company()["employees"] if names_match(person["role"], singular_role)]


def names_of_free_people(role: str) -> list[str]:
    return [person["name"] for person in employees_with_role(role) if person["available"]]


def find_partner_by_id(company: dict, partner_id: str) -> dict | None:
    for partner in company["partners"]:
        if partner["id"] == partner_id:
            return partner
    return None


def known_certificates() -> list[str]:
    """Every certificate that we or a partner have."""
    company = get_company()
    names = {certificate["name"] for certificate in company["certifications"]}
    for partner in company["partners"]:
        names.update(partner["certifications"])
    return sorted(names)


def set_available(kind: str, record_id: str, available: bool) -> dict:
    """Mark one person or partner as free or busy. The next analysis uses it.

    kind is "employees" or "partners".
    """
    with open_session() as session:
        # with_for_update locks the row, so two changes at the same time can't overwrite each other
        row = session.get(Record, COMPANY_ID, with_for_update=True)

        found = False
        changed_list = []
        for item in row.data[kind]:
            if item["id"] == record_id:
                item = item | {"available": available}
                found = True
            changed_list.append(item)
        if not found:
            raise ValueError(f"There is no {record_id} in our {kind}.")

        # We set a new dictionary, because SQLAlchemy does not see a change inside the old one
        row.data = row.data | {kind: changed_list}
        return row.data


def set_money_rules(rules: dict) -> dict:
    """Change the percentages behind every price. The next analysis uses them."""
    if rules["target_margin_pct"] < rules["min_margin_pct"]:
        raise ValueError("The margin we aim for can't be below the lowest margin we accept.")
    with open_session() as session:
        row = session.get(Record, COMPANY_ID, with_for_update=True)
        row.data = row.data | {"finance": row.data["finance"] | rules}
        return row.data
