"""The agent's notebook: what each tool found.

The program writes it, not the AI model. So the guardrails can trust it, and compare the
answer of the model with it.

    log          every tool call with its result, in order
    checks       for each requirement: which tools checked it, and if we passed
    partners     for each usable partner: which requirements it may cover
    costs        every calculation, by its number: C1, C2...
    rules        the ids of the rules that the agent found
    compared     did the agent compare the ways to deliver?
    win_chance   the answer of the prediction model
"""

CHECK_TOOLS = ("check_certificates", "check_team", "check_projects")


def new_notebook() -> dict:
    return {"log": [], "checks": {}, "partners": {}, "costs": {}, "rules": [], "compared": False, "win_chance": None}


def write_result(notebook: dict, tool: str, arguments: dict, result: dict) -> dict:
    """Note the result of one tool, and return the result that the agent will see.

    It is the same result, but a calculation also gets a number (C1), so the answer can point to it.
    """
    requirement_id = arguments.get("requirement_id")

    if tool in CHECK_TOOLS:
        problem = "" if result["met"] else _describe_problem(tool, result)
        check = {"tool": tool, "ok": result["met"], "detail": problem}
        notebook["checks"].setdefault(requirement_id, []).append(check)

    elif tool == "find_partner":
        notebook["rules"].append(result["rule_id"])
        for partner in result["partners"]:
            if partner["usable"]:
                notebook["partners"].setdefault(partner["partner_id"], []).append(requirement_id)

    elif tool == "search_rules":
        for rule in result["rules"]:
            notebook["rules"].append(rule["rule_id"])

    elif tool == "calculate_profit":
        result = _save_calculation(notebook, result)

    elif tool == "compare_ways_to_deliver":
        result = {"ways": [_save_calculation(notebook, calculation) for calculation in result["ways"]]}
        notebook["compared"] = True

    elif tool == "predict_win_chance":
        notebook["win_chance"] = result

    notebook["log"].append({"tool": tool, "args": arguments, "result": result})
    return result


def _save_calculation(notebook: dict, calculation: dict) -> dict:
    """Give a calculation the next number and save it."""
    cost_id = f"C{len(notebook['costs']) + 1}"
    calculation = {"cost_id": cost_id, **calculation}
    notebook["costs"][cost_id] = calculation
    return calculation


def _describe_problem(tool: str, result: dict) -> str:
    """Why a check failed, in a few words. Example: "not enough people: AI Engineer (1 free, 3 needed)"."""
    if tool == "check_certificates":
        missing = [row["certificate"] for row in result["certificates"] if not row["valid"]]
        return "missing " + ", ".join(missing)

    if tool == "check_team":
        gaps = []
        for row in result["roles"]:
            if row["free"] < row["needed"]:
                gaps.append(f"{row['role']} ({row['free']} free, {row['needed']} needed)")
        return "not enough people: " + ", ".join(gaps)

    return f"{len(result['projects'])} finished projects, {result['needed']} needed"
