"""Turn the tools of the MCP server into the format that OpenAI needs.

MCP and OpenAI both describe a tool with a name, a description and a JSON schema for the input.
OpenAI has a few extra rules for the schema. And we change two things ourselves:

    - we remove tender_id, so the model can't choose another tender. The app fills it in
    - we add "why", so the model explains each step to the person who is watching

Example of one definition:

    {"type": "function", "name": "check_team", "description": "Check if enough of our people...",
     "parameters": {"type": "object", "properties": {"why": ..., "requirement_id": ..., "people": ...}},
     "strict": True}
"""

from functools import cache

from ..mcp import client as mcp_client
from .answer import SUBMIT_ANSWER_TOOL, FinalAnswer

REASON_INPUT = {
    "type": "string",
    "description": "One short, simple sentence for the person watching: why you do this.",
}


@cache  # the tools don't change while the app runs
def get_tool_definitions() -> list[dict]:
    """What the model may use: every tool of the MCP server, and submit_answer to hand in the answer."""
    definitions = []
    for tool in mcp_client.list_tools():
        definitions.append(_create_definition(tool["name"], tool["description"], tool["input"]))

    # submit_answer is not on the MCP server: it does no work. It gives the final answer a fixed shape
    definitions.append(_create_definition(SUBMIT_ANSWER_TOOL, FinalAnswer.__doc__, FinalAnswer.model_json_schema()))
    return definitions


def _create_definition(name: str, description: str, input_schema: dict) -> dict:
    parameters = _convert_to_strict_schema(input_schema, input_schema.get("$defs", {}))
    parameters.pop("description", None)

    input_properties = parameters["properties"]
    input_properties.pop(mcp_client.TENDER_ID_INPUT, None)
    input_properties = {
        "why": REASON_INPUT
    } | input_properties  # "why" comes first, so the model thinks before it fills in the rest

    parameters["properties"] = input_properties
    parameters["required"] = list(input_properties)
    return {
        "type": "function",
        "name": name,
        "description": description,
        "parameters": parameters,
        "strict": True,  # OpenAI then guarantees that the input follows the schema
    }


def _convert_to_strict_schema(schema, shared_type_schemas: dict):
    """Follow OpenAI's rules for strict schemas.

    - every field is required, and other fields are not allowed
    - no default values, and no titles (they only cost tokens)
    - a link to a shared type ("$ref") is replaced by the type itself

    A schema has smaller schemas inside. So this function calls itself for each part.
    """
    if isinstance(schema, list):
        return [_convert_to_strict_schema(part, shared_type_schemas) for part in schema]
    if not isinstance(schema, dict):
        return schema
    if "$ref" in schema:
        type_name = schema["$ref"].split("/")[-1]  # "#/$defs/RoleCount" -> "RoleCount"
        return _convert_to_strict_schema(shared_type_schemas[type_name], shared_type_schemas)

    strict_schema = {}
    for key, value in schema.items():
        is_title_text = key == "title" and isinstance(value, str)  # not a field that is called "title"
        if key in ("$defs", "default") or is_title_text:
            continue
        strict_schema[key] = _convert_to_strict_schema(value, shared_type_schemas)
    if strict_schema.get("type") == "object":
        strict_schema["required"] = list(strict_schema.get("properties", {}))
        strict_schema["additionalProperties"] = False
    return strict_schema
