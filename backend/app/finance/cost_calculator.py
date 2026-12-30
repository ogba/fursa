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

The tools calculate_profit and compare_ways_to_deliver (mcp/tools.py) use calculate_cost().
"""

from ..database import company_store, tender_store
from ..documents import tender_details
from ..tracing import trace_steps


def calculate_cost(
    tender_id: str,
    team: list[dict],
    contract_value: float,
    other_costs: float,
    partner_id: str,
    delivery_option: dict,
) -> dict:
    """The full calculation for one way to deliver the work.

    The AI model chooses the team, the contract value, the other costs and the partner.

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
    team_cost = _calculate_team_cost(team) * delivery_option["labour_factor"]
    overhead = team_cost * money_rules["overhead_pct"] / 100
    reserve = (team_cost + other_costs) * money_rules["contingency_pct"] / 100
    fixed_costs = team_cost + other_costs + overhead + reserve

    # Step 3: The costs that are a part of the price
    partner_share = 0
    if partner:
        partner_share = partner["share_pct"] / 100
    guarantee_share = money_rules["guarantee_pct"] / 100

    # Step 4: If the tender gives no budget, choose the price that leaves the margin we aim for
    price_is_our_estimate = contract_value == 0
    if price_is_our_estimate:
        contract_value = _calculate_price_for_margin(
            money_rules["target_margin_pct"], fixed_costs, partner_share, guarantee_share
        )

    # Step 5: The total, the profit and the margin
    total_cost = fixed_costs + contract_value * (partner_share + guarantee_share)
    profit = contract_value - total_cost
    margin_pct = profit / contract_value * 100
    lowest_good_price = _calculate_price_for_margin(
        money_rules["min_margin_pct"], fixed_costs, partner_share, guarantee_share
    )

    # Step 6: Put the result together. We round only here, so small differences do not add up
    calculation = {
        "delivery_option": delivery_option["id"],
        "delivery_name": delivery_option["name"],
        "partner_id": partner_id,
        "team": team,
        "our_price": price_is_our_estimate,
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

    # Step 7: Record it in Langfuse
    calculation_inputs = _collect_calculation_inputs(calculation, other_costs, partner, delivery_option, money_rules)
    trace_steps.record_calculation(calculation, calculation_inputs)
    return calculation


def _calculate_price_for_margin(
    margin_pct: float, fixed_costs: float, partner_share: float, guarantee_share: float
) -> float:
    """The price that leaves this margin after every cost.

    The partner, the guarantee and our margin all take a part of the price. The rest must pay the fixed costs.

    >>> _calculate_price_for_margin(margin_pct=20, fixed_costs=80, partner_share=0, guarantee_share=0)
    100.0
    """
    return fixed_costs / (1 - partner_share - guarantee_share - margin_pct / 100)


def _calculate_team_cost(team: list[dict]) -> float:
    """People x months x average monthly cost, for every job together."""
    if not team:
        raise ValueError("Name the people who do the work.")
    total_team_cost = 0.0
    for team_member in team:
        average_monthly_cost = _calculate_average_monthly_cost(team_member["role"])
        total_team_cost += average_monthly_cost * team_member["people"] * team_member["months"]
    return total_team_cost


def _calculate_average_monthly_cost(role: str) -> float:
    """The average monthly cost of this job in our company."""
    monthly_costs = [employee["monthly_cost"] for employee in company_store.find_employees_with_role(role)]
    if not monthly_costs:
        raise ValueError(
            f"We have no {role} to take a cost from. If a partner supplies them, leave them out of the team."
        )
    return sum(monthly_costs) / len(monthly_costs)


def _check_contract_value(tender_id: str, contract_value: float) -> None:
    """An AI model must not invent a budget. The value comes from the document, or it is 0."""
    document = tender_store.get_tender(tender_id)["document"]
    value_in_document = tender_details.find_contract_terms(document)["value"]

    # The model says "no budget", but there is one
    if contract_value == 0 and value_in_document:
        raise ValueError(f"The document gives a contract value: SAR {value_in_document:,}. Use it.")

    if contract_value > 0 and not value_in_document:
        # The document has no clear "Contract value" line. Then the number must at least be somewhere in the text
        with_commas = f"{contract_value:,.0f}"  # 3,600,000
        without_commas = f"{contract_value:.0f}"  # 3600000
        in_millions = f"{contract_value / 1e6:g} million"  # 3.6 million
        if with_commas not in document and without_commas not in document and in_millions not in document:
            raise ValueError("This contract value is not in the document. Use 0, and I work out our price.")


def _collect_calculation_inputs(
    calculation: dict, other_costs: float, partner: dict | None, delivery_option: dict, money_rules: dict
) -> dict:
    """Everything that went into the calculation, so a person can check it in Langfuse."""
    team_with_costs = []
    for team_member in calculation["team"]:
        average_monthly_cost = round(_calculate_average_monthly_cost(team_member["role"]))
        team_with_costs.append(team_member | {"average_monthly_cost": average_monthly_cost})

    price_source = "given in the document"
    if calculation["our_price"]:
        price_source = "worked out from our target margin"
    partner_share_pct = 0
    if partner:
        partner_share_pct = partner["share_pct"]

    calculation_inputs = {
        "team": team_with_costs,
        "way_to_deliver": delivery_option,
        "price": price_source,
        "contract_value": calculation["contract_value"],
        "other_costs": other_costs,
        "partner_share_pct": partner_share_pct,
    }
    # The money rules also hold the ways to deliver. We show only the percentages
    for rule_name, rule_value in money_rules.items():
        if rule_name.endswith("_pct"):
            calculation_inputs[rule_name] = rule_value
    return calculation_inputs
