"""Evaluations that were saved before the names in the code became clearer must still work.

evaluations-with-old-names.json comes from the real older code: one evaluation of T-101 that waits for a
decision, and one of T-102 that stopped in the middle.
"""

import base64
import json
from pathlib import Path

import psycopg
import pytest
from psycopg import sql
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from app.agent import evaluation_manager
from app.agent.checkpoint_migration import OLD_STATE_FIELDS, migrate_saved_checkpoints
from app.agent.graph import get_agent
from app.agent.state import AgentState
from app.config import settings
from app.database import evaluation_store, event_store

SAVED_ROWS = json.loads((Path(__file__).parent / "evaluations-with-old-names.json").read_text())
WAITING_ID, STOPPED_ID = (row["id"] for row in SAVED_ROWS["runs"])
CHECKPOINT_TABLES = ("checkpoints", "checkpoint_blobs", "checkpoint_writes")


def convert_from_json(value):
    """A value from the JSON file, as PostgreSQL needs it. The file holds bytes as base64 text."""
    if isinstance(value, dict) and list(value) == ["base64"]:
        return base64.b64decode(value["base64"])
    return Jsonb(value) if isinstance(value, dict | list) else value


def read_checkpoint_rows(connection) -> dict:
    """What LangGraph has saved for the two old evaluations."""
    rows_by_table = {}
    for table in CHECKPOINT_TABLES:
        query = f"SELECT * FROM {table} WHERE thread_id = ANY(%s)"
        rows_by_table[table] = connection.execute(query, [[WAITING_ID, STOPPED_ID]]).fetchall()
    return rows_by_table


@pytest.fixture
def connection():
    """The database with the old rows in it."""
    checkpoint_saver = get_agent().checkpointer
    with psycopg.connect(settings().database_url, autocommit=True, row_factory=dict_row) as connection:
        for table, rows in SAVED_ROWS.items():
            for row in rows:
                insert = sql.SQL("INSERT INTO {} ({}) VALUES ({})").format(
                    sql.Identifier(table),
                    sql.SQL(", ").join(map(sql.Identifier, row)),
                    sql.SQL(", ").join([sql.Placeholder()] * len(row)),
                )
                connection.execute(insert, [convert_from_json(value) for value in row.values()])
        yield connection
    for evaluation_id in (WAITING_ID, STOPPED_ID):
        checkpoint_saver.delete_thread(evaluation_id)


def test_every_field_gets_its_new_name(connection):
    migrate_saved_checkpoints(connection)
    config = evaluation_manager._get_langgraph_config(WAITING_ID)
    state = get_agent().get_state(config).values
    assert state.keys() == AgentState.__annotations__.keys()
    assert state["evaluation_id"] == WAITING_ID
    assert state["tender_and_company_context"]["available_people_by_role"]
    assert state["tool_evidence"]["finished_tool_calls"][0]["tool_name"] == "read_tender"
    assert state["tool_evidence"]["requirement_checks"]["M1"][0]["passed"] is True
    saved_channels = {row["channel"] for row in read_checkpoint_rows(connection)["checkpoint_blobs"]}
    assert not saved_channels & set(OLD_STATE_FIELDS)


def test_a_second_start_changes_nothing(connection):
    migrate_saved_checkpoints(connection)
    after_first_start = read_checkpoint_rows(connection)
    migrate_saved_checkpoints(connection)
    assert read_checkpoint_rows(connection) == after_first_start


def test_the_manager_can_decide_on_an_old_evaluation(connection):
    migrate_saved_checkpoints(connection)
    evaluation_manager.apply_manager_decision(WAITING_ID, "look_again", "Any other way?", wait_until_finished=True)
    evaluation = evaluation_store.get_evaluation(WAITING_ID)
    assert (evaluation.status, evaluation.final_recommendation["decision"]) == ("waiting", "bid")
    evaluation_manager.apply_manager_decision(WAITING_ID, "approve", "")
    assert evaluation_store.get_evaluation(WAITING_ID).status == "approved"


def test_an_old_stopped_evaluation_continues_where_it_stopped(connection):
    migrate_saved_checkpoints(connection)
    evaluation_manager.continue_evaluation(STOPPED_ID, wait_until_finished=True)
    evaluation = evaluation_store.get_evaluation(STOPPED_ID)
    assert (evaluation.status, evaluation.final_recommendation["decision"]) == ("waiting", "bid_with_partner")
    called_tools = [event["tool"] for event in event_store.list_events(STOPPED_ID) if event["kind"] == "tool_call"]
    assert called_tools.count("read_tender") == 1  # the finished steps are not done again
