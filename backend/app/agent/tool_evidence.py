"""The evidence: what each tool found.

The program writes it, not the AI model. So the guardrails can trust it, and compare the
answer of the model with it.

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

    if tool_name in REQUIREMENT_CHECK_TOOLS:
        requirement_check = {
            "tool_name": tool_name,
            "passed": result["met"],
            "failure_reason": "" if result["met"] else _describe_failure(tool_name, result),
        }
        tool_evidence["requirement_checks"].setdefault(requirement_id, []).append(requirement_check)

    elif tool_name == "find_partner":
        tool_evidence["found_rule_ids"].append(result["rule_id"])
        for partner in result["partners"]:
            if partner["usable"]:
                covered_requirements = tool_evidence["requirements_covered_by_partner"]
                covered_requirements.setdefault(partner["partner_id"], []).append(requirement_id)

    elif tool_name == "search_rules":
        for rule in result["rules"]:
            tool_evidence["found_rule_ids"].append(rule["rule_id"])

    elif tool_name == "calculate_profit":
        result = _save_calculation(tool_evidence, result)

    elif tool_name == "compare_ways_to_deliver":
        numbered_calculations = [_save_calculation(tool_evidence, calculation) for calculation in result["ways"]]
        result = {"ways": numbered_calculations}
        tool_evidence["delivery_options_compared"] = True

    elif tool_name == "predict_win_chance":
        tool_evidence["win_prediction"] = result

    finished_tool_call = {"tool_name": tool_name, "arguments": arguments, "result": result}
    tool_evidence["finished_tool_calls"].append(finished_tool_call)
    return result


def _save_calculation(tool_evidence: dict, calculation: dict) -> dict:
    """Give a calculation the next number and save it."""
    calculation_id = f"C{len(tool_evidence['calculations']) + 1}"
    numbered_calculation = {"cost_id": calculation_id, **calculation}
    tool_evidence["calculations"][calculation_id] = numbered_calculation
    return numbered_calculation


def _describe_failure(tool_name: str, result: dict) -> str:
    """Why a check failed, in a few words. Example: "not enough people: AI Engineer (1 free, 3 needed)"."""
    if tool_name == "check_certificates":
        missing_certificates = [row["certificate"] for row in result["certificates"] if not row["valid"]]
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
