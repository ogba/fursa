"""The agent's notebook: what each tool found. The final answer is compared with it."""


def new() -> dict:
    return {"log": [], "checks": {}, "partners": {}, "costs": {}, "rules": [], "compared": False, "win_chance": None, "requirements": []}


def _detail(tool: str, found: dict) -> str:
    if tool == "check_certificates":
        return "missing " + ", ".join(c["certificate"] for c in found["certificates"] if not c["valid"])
    if tool == "check_team":
        return "not enough people: " + ", ".join(f"{r['role']} ({r['free']} free, {r['needed']} needed)" for r in found["roles"] if r["free"] < r["needed"])
    return f"{len(found['projects'])} finished projects, {found['needed']} needed"


def write(book: dict, tool: str, args: dict, found: dict) -> dict:
    """Note one result. Costs get a number (C1, C2...) so the answer can point to one of them."""
    number = args.get("requirement_id")
    if tool in ("check_certificates", "check_team", "check_projects"):
        book["checks"].setdefault(number, []).append({"ok": found["met"], "detail": "" if found["met"] else _detail(tool, found)})
    elif tool == "note_requirements":
        book["requirements"] = found["requirements"]
    elif tool == "find_partner":
        book["rules"].append(found["rule_id"])
        for partner in found["partners"]:
            if partner["usable"]:
                book["partners"].setdefault(partner["partner_id"], []).append(number)
    elif tool == "search_rules":
        book["rules"] += [r["rule_id"] for r in found["rules"]]
    elif tool == "predict_win_chance":
        book["win_chance"] = found
    elif tool == "calculate_profit":
        found = _numbered(book, found)
    elif tool == "compare_ways_to_deliver":
        found = {"ways": [_numbered(book, way) for way in found["ways"]]}
        book["compared"] = True
    book["log"].append({"tool": tool, "args": args, "result": found})
    return found


def _numbered(book: dict, cost: dict) -> dict:
    cost = {"cost_id": f"C{len(book['costs']) + 1}", **cost}
    book["costs"][cost["cost_id"]] = cost
    return cost
