"""The chat about a finished evaluation: ask a question, and follow how the agent answers it."""

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from ..agent import chat
from ..database import chat_store
from ..database.tables import ChatQuestion
from ..tracing import recorder
from .runs import find_evaluation

router = APIRouter()


# The JSON that the screen sends. (This is a # comment: FastAPI would publish a text in quotes)
class QuestionRequest(BaseModel):
    question: str = Field(max_length=2000)


@router.get("/runs/{evaluation_id}/chat")
def list_questions(evaluation_id: str) -> list[dict]:
    # While the agent answers, the screen asks for this again and again, and shows the new steps
    find_evaluation(evaluation_id)
    return _summarize_chat(evaluation_id)


@router.post("/runs/{evaluation_id}/chat")
def ask_question(evaluation_id: str, request_body: QuestionRequest) -> list[dict]:
    # The agent works in its own thread. So this answer comes at once
    question = request_body.question.strip()
    if not question:
        raise HTTPException(422, "Please write a question first.")
    chat.ask_question(find_evaluation(evaluation_id), question)
    return _summarize_chat(evaluation_id)


def _summarize_chat(evaluation_id: str) -> list[dict]:
    """The whole chat, the oldest question first."""
    return [_summarize_question(question) for question in chat_store.list_questions(evaluation_id)]


def _summarize_question(question: ChatQuestion) -> dict:
    """What the screen shows. The conversation for the AI model stays on the server."""
    return {
        "id": question.id,
        "question": question.question,
        "status": question.status,
        "answer": question.answer,
        "error": question.error_message,
        "steps": question.steps,
        "usage": question.token_usage,
        "seconds": question.working_seconds,
        "trace": recorder.trace_link(recorder.chat_trace_key(question.evaluation_id, question.id)),
        "created_at": question.created_at.isoformat(),
    }
