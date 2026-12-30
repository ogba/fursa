"""The evidence: what each tool found.

The program writes it, not the AI model. So the guardrails can trust it, and compare the
answer of the model with it. graph.py calls record_tool_result() after every tool.

    finished_tool_calls              every tool call with its result, in order
    requirement_checks               for each requirement: which tools checked it, and if we passed
    requirements_covered_by_partner  for each usable partner: which requirements it may cover
    calculations                     every calculation, by its number: C1, C2...
    found_rule_ids                   the ids of the rules that the agent found
    delivery_options_compared        did the agent compare the ways to deliver?
    win_prediction                   the answer of the prediction model
"""

REQUIREMENT_CHECK_TOOLS = ("check_certificates", "check_team", "check_projects")


def create_empty_evidence() -> dict:
    """The evidence at the start of an evaluation. state.py uses this."""
    return {
        "finished_tool_calls": [],
        "requirement_checks": {},
        "requirements_covered_by_partner": {},
        "calculations": {},
        "found_rule_ids": [],
        "delivery_options_compared": False,
        "win_prediction": None,
    }


def record_tool_result(tool_evidence: dict, tool_name: str, arguments: dict, result: dict) -> dict:
    """Save the result of one tool in the evidence, and return the result that the agent will see.

    It is the same result, but a calculation also gets a number (C1), so the answer can point to it.
    """
    requirement_id = arguments.get("requirement_id")

    # Step 1: Save what the guardrails will need. Each kind of tool has its own place
    if tool_name in REQUIREMENT_CHECK_TOOLS:
        failure_reason = ""
        if not result["met"]:
            failure_reason = _describe_failure(tool_name, result)
        requirement_check = {"tool_name": tool_name, "passed": result["met"], "failure_reason": failure_reason}
        _add_to_list(tool_evidence["requirement_checks"], requirement_id, requirement_check)

    elif tool_name == "find_partner":
        tool_evidence["found_rule_ids"].append(result["rule_id"])
        for partner in result["partners"]:
            if partner["usable"]:
                _add_to_list(tool_evidence["requirements_covered_by_partner"], partner["partner_id"], requirement_id)

    elif tool_name == "search_rules":
        for rule in result["rules"]:
            tool_evidence["found_rule_ids"].append(rule["rule_id"])

    elif tool_name == "calculate_profit":
        result = _save_calculation(tool_evidence, result)

    elif tool_name == "compare_ways_to_deliver":
        numbered_calculations = []
        for calculation in result["ways"]:
            numbered_calculations.append(_save_calculation(tool_evidence, calculation))
        result = {"ways": numbered_calculations}
        tool_evidence["delivery_options_compared"] = True

    elif tool_name == "predict_win_chance":
        tool_evidence["win_prediction"] = result

    # Step 2: Save the whole call too. The built-in rules read this list to choose the next step
    finished_tool_call = {"tool_name": tool_name, "arguments": arguments, "result": result}
    tool_evidence["finished_tool_calls"].append(finished_tool_call)
    return result


def _add_to_list(lists_by_key: dict[str, list], key: str, new_item) -> None:
    """Add an item to the list with this key. The first time, there is no list yet, so we create it."""
    if key not in lists_by_key:
        lists_by_key[key] = []
    lists_by_key[key].append(new_item)


def _save_calculation(tool_evidence: dict, calculation: dict) -> dict:
    """Give a calculation the next number and save it."""
    calculation_id = f"C{len(tool_evidence['calculations']) + 1}"
    numbered_calculation = {"cost_id": calculation_id, **calculation}
    tool_evidence["calculations"][calculation_id] = numbered_calculation
    return numbered_calculation


def _describe_failure(tool_name: str, result: dict) -> str:
    """Why a check failed, in a few words. Example: "not enough people: AI Engineer (1 free, 3 needed)"."""
    if tool_name == "check_certificates":
        missing_certificates = []
        for certificate_check in result["certificates"]:
            if not certificate_check["valid"]:
                missing_certificates.append(certificate_check["certificate"])
        return "missing " + ", ".join(missing_certificates)

    if tool_name == "check_team":
        missing_people = []
        for role_check in result["roles"]:
            if role_check["free"] < role_check["needed"]:
                missing_people.append(
                    f"{role_check['role']} ({role_check['free']} free, {role_check['needed']} needed)"
                )
        return "not enough people: " + ", ".join(missing_people)

    return f"{len(result['projects'])} finished projects, {result['needed']} needed"
