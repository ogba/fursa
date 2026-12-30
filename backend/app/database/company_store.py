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


def find_employees_with_role(role: str) -> list[dict]:
    """Our people with this job. "AI Engineers" also finds "AI Engineer"."""
    role_in_singular = role.rstrip("s")
    return [employee for employee in get_company()["employees"] if names_match(employee["role"], role_in_singular)]


def list_names_of_available_people(role: str) -> list[str]:
    return [employee["name"] for employee in find_employees_with_role(role) if employee["available"]]


def find_partner_by_id(company: dict, partner_id: str) -> dict | None:
    for partner in company["partners"]:
        if partner["id"] == partner_id:
            return partner
    return None


def list_known_certificates() -> list[str]:
    """Every certificate that we or a partner have."""
    company = get_company()
    certificate_names = {certificate["name"] for certificate in company["certifications"]}
    for partner in company["partners"]:
        certificate_names.update(partner["certifications"])
    return sorted(certificate_names)


def set_availability(list_name: str, person_or_partner_id: str, is_available: bool) -> dict:
    """Mark one person or partner as free or busy. The next analysis uses it.

    list_name is "employees" or "partners".
    """
    with open_session() as session:
        # with_for_update locks the row, so two changes at the same time can't overwrite each other
        company_record = session.get(Record, COMPANY_ID, with_for_update=True)

        was_found = False
        updated_list = []
        for person_or_partner in company_record.data[list_name]:
            if person_or_partner["id"] == person_or_partner_id:
                person_or_partner = person_or_partner | {"available": is_available}
                was_found = True
            updated_list.append(person_or_partner)
        if not was_found:
            raise ValueError(f"There is no {person_or_partner_id} in our {list_name}.")

        # We set a new dictionary, because SQLAlchemy does not see a change inside the old one
        company_record.data = company_record.data | {list_name: updated_list}
        return company_record.data


def update_money_rules(new_money_rules: dict) -> dict:
    """Change the percentages behind every price. The next analysis uses them."""
    if new_money_rules["target_margin_pct"] < new_money_rules["min_margin_pct"]:
        raise ValueError("The margin we aim for can't be below the lowest margin we accept.")
    with open_session() as session:
        company_record = session.get(Record, COMPANY_ID, with_for_update=True)
        company_record.data = company_record.data | {"finance": company_record.data["finance"] | new_money_rules}
        return company_record.data
