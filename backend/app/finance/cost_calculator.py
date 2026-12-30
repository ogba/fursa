"""Work out the cost, the profit and the margin of a tender.

An AI model is not reliable with numbers. So the model only chooses the team, and this file does
the arithmetic. The same input always gives the same result.

    team cost    = people x months x average monthly cost of that job
    overhead     = a % of the team cost               (office, tools, management)
    reserve      = a % of the team cost + other costs (for surprises)
    fixed costs  = team cost + other costs + overhead + reserve

    partner      = a % of the price
    guarantee    = a % of the price                   (the bank guarantee)

    profit       = price - all costs
    margin       = profit / price

The percentages are the "money rules" on the company page. They live in the database.
"""

from ..database import company_store, tender_store
from ..documents import tender_details
from ..tracing import recorder


def calculate_cost(
    tender_id: str,
    team: list[dict],
    contract_value: float,
    other_costs: float,
    partner_id: str,
    delivery_option: dict,
) -> dict:
    """The full calculation for one way to deliver the work.

    team              [{"role": "AI Engineer", "people": 2, "months": 6}]
    contract_value    the price in the document, or 0 if there is none. Then we work out our own price
    delivery_option   one of our ways to work: {"id": ..., "name": ..., "labour_factor": 1.0}
    """
    # Step 1: Refuse wrong input. The agent reads the message and corrects itself
    if contract_value < 0 or other_costs < 0:
        raise ValueError("The contract value and other costs can't be negative.")
    _check_contract_value(tender_id, contract_value)
    company = company_store.get_company()
    partner = company_store.find_partner_by_id(company, partner_id)
    if partner_id and not partner:
        raise ValueError(f"There is no partner {partner_id}.")

    # Step 2: The costs that do not depend on the price
    money_rules = company["finance"]
    team_cost = _team_cost(team) * delivery_option["labour_factor"]
    overhead = team_cost * money_rules["overhead_pct"] / 100
    reserve = (team_cost + other_costs) * money_rules["contingency_pct"] / 100
    fixed_costs = team_cost + other_costs + overhead + reserve

    # Step 3: The costs that are a part of the price
    partner_share = partner["share_pct"] / 100 if partner else 0
    guarantee_share = money_rules["guarantee_pct"] / 100

    # Step 4: If the tender gives no budget, choose the price that leaves the margin we aim for
    is_our_price = contract_value == 0
    if is_our_price:
        contract_value = _price_for_margin(
            money_rules["target_margin_pct"], fixed_costs, partner_share, guarantee_share
        )

    # Step 5: The total, the profit and the margin
    total_cost = fixed_costs + contract_value * (partner_share + guarantee_share)
    profit = contract_value - total_cost
    margin_pct = profit / contract_value * 100
    lowest_good_price = _price_for_margin(money_rules["min_margin_pct"], fixed_costs, partner_share, guarantee_share)

    calculation = {
        "delivery_option": delivery_option["id"],
        "delivery_name": delivery_option["name"],
        "partner_id": partner_id,
        "team": team,
        "our_price": is_our_price,
        "contract_value": round(contract_value),
        "team_cost": round(team_cost),
        "other_costs": round(other_costs),
        "overhead": round(overhead),
        "reserve": round(reserve),
        "partner_cost": round(contract_value * partner_share),
        "guarantee": round(contract_value * guarantee_share),
        "total_cost": round(total_cost),
        "profit": round(profit),
        "margin_pct": round(margin_pct, 1),
        "minimum_margin_pct": money_rules["min_margin_pct"],
        # Rounded, so a tiny computer error (14.999999999) does not fail a margin of exactly 15
        "good_enough": round(margin_pct, 6) >= money_rules["min_margin_pct"],
        "lowest_good_price": round(lowest_good_price),
    }
    _record_calculation(calculation, team, other_costs, partner, delivery_option, money_rules)
    return calculation


def _price_for_margin(margin_pct: float, fixed_costs: float, partner_share: float, guarantee_share: float) -> float:
    """The price that leaves this margin after every cost.

    The partner, the guarantee and our margin all take a part of the price. The rest must pay the fixed costs.

    >>> _price_for_margin(margin_pct=20, fixed_costs=80, partner_share=0, guarantee_share=0)
    100.0
    """
    return fixed_costs / (1 - partner_share - guarantee_share - margin_pct / 100)


def _team_cost(team: list[dict]) -> float:
    if not team:
        raise ValueError("Name the people who do the work.")
    total = 0.0
    for member in team:
        total += _average_monthly_cost(member["role"]) * member["people"] * member["months"]
    return total


def _average_monthly_cost(role: str) -> float:
    """The average monthly cost of this job in our company."""
    monthly_costs = [person["monthly_cost"] for person in company_store.employees_with_role(role)]
    if not monthly_costs:
        raise ValueError(
            f"We have no {role} to take a cost from. If a partner supplies them, leave them out of the team."
        )
    return sum(monthly_costs) / len(monthly_costs)


def _check_contract_value(tender_id: str, contract_value: float) -> None:
    """An AI model must not invent a budget. The value comes from the document, or it is 0."""
    document = tender_store.get_tender(tender_id)["document"]
    value_in_document = tender_details.find_contract_terms(document)["value"]

    if contract_value == 0 and value_in_document:
        raise ValueError(f"The document gives a contract value: SAR {value_in_document:,}. Use it.")

    if contract_value > 0 and not value_in_document:
        # The document has no clear "Contract value" line. Then the number must at least be somewhere in the text
        ways_to_write_it = (f"{contract_value:,.0f}", f"{contract_value:.0f}", f"{contract_value / 1e6:g} million")
        is_in_document = any(written in document for written in ways_to_write_it)
        if not is_in_document:
            raise ValueError("This contract value is not in the document. Use 0, and I work out our price.")


def _record_calculation(
    calculation: dict,
    team: list[dict],
    other_costs: float,
    partner: dict | None,
    delivery_option: dict,
    money_rules: dict,
) -> None:
    """Show the calculation in Langfuse: what went in, what came out, and the formulas."""
    team_with_costs = []
    for member in team:
        average = round(_average_monthly_cost(member["role"]))
        team_with_costs.append(member | {"average_monthly_cost": average})

    assumptions = {
        "team": team_with_costs,
        "way_to_deliver": delivery_option,
        "price": "worked out from our target margin" if calculation["our_price"] else "given in the document",
        "contract_value": calculation["contract_value"],
        "other_costs": other_costs,
        "partner_share_pct": partner["share_pct"] if partner else 0,
    }
    for name, value in money_rules.items():
        if name.endswith("_pct"):
            assumptions[name] = value

    formulas = {
        "overhead": "overhead % of the team cost",
        "reserve": "contingency % of team cost + other costs",
        "partner_and_guarantee": "their % of the contract value",
        "margin": "(contract value - total cost) / contract value",
    }
    title = recorder.title_with_detail(f"Finance · {delivery_option['name']}", f"margin {calculation['margin_pct']}%")
    recorder.record_finished_step(title, "span", assumptions, calculation, metadata=formulas)
