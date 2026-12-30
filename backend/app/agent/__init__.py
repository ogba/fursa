"""The agent: how it thinks, uses tools, is checked, and waits for a person.

evaluation_manager.py     starts, continues and decides evaluations. The API calls it
graph.py                  the LangGraph workflow: think -> use_tools -> check -> you_decide
state.py                  what the agent remembers between the steps
next_step.py              who chooses the next action: the AI model or the built-in rules
openai_model.py           sends one request to OpenAI
tool_definitions.py       turns the MCP tools into the format that OpenAI needs
instructions.md           the prompt
built_in_rules.py         replaces the AI model when there is no OpenAI key
tool_evidence.py          what the tools found
answer.py                 the shape of the final answer
guardrails.py             compares the answer with the evidence
card_reader.py            reads the title and the dates of an uploaded file with the AI model
checkpoint_migration.py   brings evaluations that were saved with older field names up to date
errors.py                 errors that a person can understand
"""
