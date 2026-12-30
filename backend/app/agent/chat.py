"""Chat with the agent about a finished evaluation.

The graph in graph.py always does the same job: it evaluates a tender and hands in a recommendation.
A question needs something else. So the chat has its own, smaller loop, and the question decides the path:

    think -> answer                              the agent knows it already
    think -> use tools -> think -> ... -> answer   it has to check or calculate something first

The AI model sees the whole evaluation and the earlier questions. It uses the same MCP tools as the
graph, but it can't hand in a new recommendation. So a chat never changes the result or the decision.
"""

import copy
import logging
import threading
import time

from fastapi import HTTPException

from ..config import settings
from ..database import chat_store, tender_store
from ..database.tables import Evaluation
from ..mcp import client as mcp_client
from ..tracing import recorder, trace_steps
from .errors import AgentStopped
from .graph import create_tool_result_message, get_agent, read_tool_arguments
from .openai_model import ask_openai_in_chat

logger = logging.getLogger("fursa")

STATUSES_WITH_CHAT = ("waiting", "approved", "rejected")  # the evaluation is finished, so its conversation is complete

_answering_evaluation_ids: set[str] = set()  # the evaluations where the agent answers a question now
_answering_lock = threading.Lock()  # only one thread at a time may change the set above


# ---- What the API can do ----------------------------------------------------------


def ask_question(evaluation: Evaluation, question: str, wait_until_finished: bool = False) -> None:
    """Save the question, and answer it in its own thread. The screen follows the saved steps.

    wait_until_finished=True is for the tests.
    """
    # Step 1: Refuse what can't work, before anything is saved
    if not settings().openai_key_is_set:
        raise HTTPException(409, "The chat needs an AI model. Add OPENAI_API_KEY to the .env file.")
    if evaluation.status not in STATUSES_WITH_CHAT:
        raise HTTPException(409, "You can chat when the agent has finished its analysis.")

    # Step 2: One question at a time, because the next one builds on the answer
    with _answering_lock:
        if evaluation.id in _answering_evaluation_ids:
            raise HTTPException(409, "The agent is still answering your last question.")
        _answering_evaluation_ids.add(evaluation.id)

    # Step 3: Start the work. If it can't start, the next question must still be possible
    try:
        conversation = _build_conversation(evaluation.id)
        question_id = chat_store.add_question(evaluation.id, question)
        chat_arguments = (evaluation, question_id, question, conversation)
        if not wait_until_finished:
            threading.Thread(target=_answer_and_save_outcome, args=chat_arguments, daemon=True).start()
    except BaseException:
        _forget_working_question(evaluation.id)
        raise
    if wait_until_finished:
        _answer_and_save_outcome(*chat_arguments)


def is_any_question_working() -> bool:
    """Does the agent answer a question now? The reset uses this."""
    return bool(_answering_evaluation_ids)


# ---- The work, in its own thread ------------------------------------------------------


def _answer_and_save_outcome(evaluation: Evaluation, question_id: int, question: str, conversation: list[dict]) -> None:
    """Nobody waits for this thread. So every error must end here, as a message that the screen can show."""
    try:
        try:
            _answer_question(evaluation, question_id, question, conversation)
        except (AgentStopped, mcp_client.McpServerDown) as error:
            chat_store.save_failure(question_id, str(error))  # our own errors are written for people
        except Exception:
            logger.exception("question %s about evaluation %s failed", question_id, evaluation.id)
            chat_store.save_failure(question_id, "Something went wrong. Please try again.")
    finally:
        _forget_working_question(evaluation.id)
        recorder.send_now()


def _answer_question(evaluation: Evaluation, question_id: int, question: str, conversation: list[dict]) -> None:
    """The loop of the chat: ask the model, run the tools it chose, and ask again until it answers in words."""
    tender = tender_store.get_tender(evaluation.tender_id)
    new_items = [{"role": "user", "content": question}]
    used_tools = []
    with (
        recorder.record_chat_question(evaluation.id, tender, question),
        trace_steps.open_chat_question(evaluation.id, question_id, question) as trace_step,
    ):
        maximum_turns = settings().chat_max_turns
        for turn in range(1, maximum_turns + 1):
            # Step 1: Ask the model. In its last turn it gets no tools, so it must answer with what it knows
            chat_store.save_step(question_id, "node", node="think")
            reply = ask_openai_in_chat(conversation + new_items, may_use_tools=turn < maximum_turns)
            chat_store.add_token_usage(question_id, reply["token_usage"])
            new_items += reply["new_conversation_items"]

            # Step 2: No tool call means: this is the answer
            tool_calls = [item for item in reply["new_conversation_items"] if item.get("type") == "function_call"]
            if not tool_calls:
                answer = _read_answer(reply["new_conversation_items"])
                chat_store.save_step(question_id, "answered")
                chat_store.save_answer(question_id, answer, new_items)
                trace_step.update(output={"answer": answer, "tools_used": used_tools})
                return

            # Step 3: Run the tools. The model reads the results in its next turn
            for tool_call in tool_calls:
                used_tools.append(tool_call["name"])
                tool_result = _run_tool_call(question_id, evaluation.tender_id, tool_call)
                new_items.append(create_tool_result_message(tool_call, tool_result))
    raise AgentStopped("The agent did not find an answer. Try to ask in another way.")


def _run_tool_call(question_id: int, tender_id: str, tool_call: dict) -> dict:
    """Call one tool through MCP, and show the call and its result on the screen."""
    tool_name = tool_call["name"]
    call_id = tool_call["call_id"]
    arguments = read_tool_arguments(tool_call)
    reason = arguments.pop("why", "")
    chat_store.save_step(question_id, "tool_call", call=call_id, tool=tool_name, why=reason, args=arguments)

    started_at = time.monotonic()
    with trace_steps.open_chat_tool_call(call_id, tool_name, reason, arguments) as trace_step:
        try:
            tool_result = mcp_client.call_tool(tool_name, arguments, tender_id)
            tool_succeeded = True
        except mcp_client.ToolCallError as error:
            # A wrong input is not the end. The model reads the message and tries again
            tool_result = {"error": str(error)}
            tool_succeeded = False
            trace_steps.add_warning(trace_step, str(error))
        trace_step.update(output=tool_result)

    chat_store.save_step(
        question_id,
        "tool_result",
        call=call_id,
        tool=tool_name,
        ok=tool_succeeded,
        result=tool_result,
        seconds=round(time.monotonic() - started_at, 2),
    )
    return tool_result


# ---- Small helpers -------------------------------------------------------------------------


def _build_conversation(evaluation_id: str) -> list[dict]:
    """What the model remembers: the whole evaluation, and then every question that was answered."""
    saved_state = get_agent().get_state({"configurable": {"thread_id": evaluation_id}})
    conversation = copy.copy(saved_state.values["conversation_history"])
    for earlier_question in chat_store.list_questions(evaluation_id):
        if earlier_question.status == "answered":
            conversation += earlier_question.conversation_items
    return conversation


def _read_answer(conversation_items: list[dict]) -> str:
    """The text in the reply of the model. If the model refuses, its reason is the answer."""
    text_parts = []
    for item in conversation_items:
        if item.get("type") == "message":
            for content_part in item["content"]:
                text_parts.append(content_part.get("text") or content_part.get("refusal") or "")
    answer = "\n".join(text_parts).strip()
    if not answer:
        raise AgentStopped("The agent did not find an answer. Try to ask in another way.")
    return answer


def _forget_working_question(evaluation_id: str) -> None:
    with _answering_lock:
        _answering_evaluation_ids.discard(evaluation_id)
