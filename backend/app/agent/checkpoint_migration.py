"""Bring evaluations that were saved with older field names up to date.

LangGraph saves every field of the state under its name. The names in state.py and tool_evidence.py
became clearer, so an evaluation that was saved before needs the same new names. Without this, it would
look empty, and nobody could decide on it or continue it.

This runs when the app starts (get_agent in graph.py). If everything is up to date, it changes nothing.
To understand the agent, you can skip this file.

LangGraph keeps an evaluation in three tables:

    checkpoints         one row after each step, with the small values and a version for each field
    checkpoint_blobs    the big values, such as the conversation
    checkpoint_writes   what each step wrote
"""

from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer
from psycopg import Connection
from psycopg.types.json import Jsonb

NEW_STATE_FIELDS = {
    "run_id": "evaluation_id",
    "mode": "execution_mode",
    "case": "tender_and_company_context",
    "items": "conversation_history",
    "book": "tool_evidence",
    "turns": "agent_iteration_count",
    "returns": "validation_rejection_count",
    "result": "final_recommendation",
    "question": "manager_investigation_request",
}
NEW_CONTEXT_FIELDS = {
    "document": "document_text",
    "free_people": "available_people_by_role",
    "partner_names": "partner_names_by_id",
}
NEW_EVIDENCE_FIELDS = {
    "log": "finished_tool_calls",
    "checks": "requirement_checks",
    "partners": "requirements_covered_by_partner",
    "costs": "calculations",
    "rules": "found_rule_ids",
    "compared": "delivery_options_compared",
    "win_chance": "win_prediction",
}
NEW_TOOL_CALL_FIELDS = {"tool": "tool_name", "args": "arguments"}
NEW_REQUIREMENT_CHECK_FIELDS = {"tool": "tool_name", "ok": "passed", "detail": "failure_reason"}

OLD_STATE_FIELDS = list(NEW_STATE_FIELDS)
START_FIELD = "__start__"  # LangGraph's own field: the whole first state, as we gave it


def migrate_saved_checkpoints(connection: Connection) -> None:
    """Everything happens in one transaction: if one row fails, no row changes."""
    with connection.transaction():
        _migrate_saved_values(connection, "checkpoint_blobs")
        _migrate_saved_values(connection, "checkpoint_writes")
        _migrate_checkpoint_rows(connection)


def _migrate_saved_values(connection: Connection, table_name: str) -> None:
    """The two tables with values. "ctid" is PostgreSQL's own address of a row."""
    serializer = JsonPlusSerializer()
    saved_rows = connection.execute(
        f"SELECT ctid, channel, type, blob FROM {table_name} WHERE channel = ANY(%s)",
        [[*OLD_STATE_FIELDS, START_FIELD]],
    ).fetchall()

    for row in saved_rows:
        # Step 1: Read the old value. The serializer turns LangGraph's bytes into Python values, and back
        old_field = row["channel"]
        old_value = serializer.loads_typed((row["type"], row["blob"]))

        # Step 2: Give it the new names
        if old_field == START_FIELD:
            new_field = START_FIELD
            new_value = _rename_first_state(old_value)
        else:
            new_field = NEW_STATE_FIELDS[old_field]
            new_value = _rename_inside(old_field, old_value)
        if new_field == old_field and new_value == old_value:
            continue  # this first state has the new names already

        # Step 3: Save it in the same row
        value_type, value_bytes = serializer.dumps_typed(new_value)
        connection.execute(
            f"UPDATE {table_name} SET channel = %s, type = %s, blob = %s WHERE ctid = %s",
            [new_field, value_type, value_bytes, row["ctid"]],
        )


def _migrate_checkpoint_rows(connection: Connection) -> None:
    """The table with the versions. It uses the field names in four places."""
    saved_rows = connection.execute(
        "SELECT ctid, checkpoint FROM checkpoints WHERE checkpoint -> 'channel_versions' ?| %s", [OLD_STATE_FIELDS]
    ).fetchall()

    for row in saved_rows:
        checkpoint = row["checkpoint"]
        for part in ("channel_values", "channel_versions"):
            checkpoint[part] = _rename_keys(checkpoint[part], NEW_STATE_FIELDS)
        for step_name, seen_versions in checkpoint["versions_seen"].items():
            checkpoint["versions_seen"][step_name] = _rename_keys(seen_versions, NEW_STATE_FIELDS)
        if checkpoint.get("updated_channels"):
            updated_fields = [NEW_STATE_FIELDS.get(field, field) for field in checkpoint["updated_channels"]]
            checkpoint["updated_channels"] = sorted(updated_fields)
        connection.execute("UPDATE checkpoints SET checkpoint = %s WHERE ctid = %s", [Jsonb(checkpoint), row["ctid"]])


# ---- Rename the fields of one value --------------------------------------------------


def _rename_first_state(first_state: dict) -> dict:
    """The first state of an evaluation is saved as one value, with all fields inside."""
    renamed_state = {}
    for field, value in first_state.items():
        new_field = NEW_STATE_FIELDS.get(field, field)  # a field without a new name keeps its name
        renamed_state[new_field] = _rename_inside(field, value)
    return renamed_state


def _rename_inside(old_field: str, value):
    """Two fields have dictionaries inside with older names too. All other values stay as they are."""
    if old_field == "case":
        return _rename_keys(value, NEW_CONTEXT_FIELDS)
    if old_field == "book":
        return _rename_evidence(value)
    return value


def _rename_evidence(old_evidence: dict) -> dict:
    """The evidence has lists with dictionaries inside, and those have older names too."""
    evidence = _rename_keys(old_evidence, NEW_EVIDENCE_FIELDS)
    evidence["finished_tool_calls"] = [
        _rename_keys(tool_call, NEW_TOOL_CALL_FIELDS) for tool_call in evidence["finished_tool_calls"]
    ]
    for requirement_id, checks in evidence["requirement_checks"].items():
        evidence["requirement_checks"][requirement_id] = [
            _rename_keys(check, NEW_REQUIREMENT_CHECK_FIELDS) for check in checks
        ]
    return evidence


def _rename_keys(values: dict, new_names: dict[str, str]) -> dict:
    """The same values under their new names. A name that is not in the list stays.

    >>> _rename_keys({"turns": 3, "other": 1}, {"turns": "agent_iteration_count"})
    {'agent_iteration_count': 3, 'other': 1}
    """
    renamed_values = {}
    for name, value in values.items():
        new_name = new_names.get(name, name)
        renamed_values[new_name] = value
    return renamed_values
