"""The shape of the final answer.

The AI model hands in its answer with a tool called submit_answer. The input of that tool is the
FinalAnswer class below. Pydantic makes a JSON schema from it, and OpenAI must follow that schema.
So the AI model reads the descriptions and the text under "class FinalAnswer": they are a part of the prompt.

The model fills it in. graph.py checks its shape, and guardrails.py checks its content.
"""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

SUBMIT_ANSWER_TOOL = "submit_answer"  # the name of the tool that hands in the answer


# The other classes here inherit from this one, so they all refuse unknown fields.
# These notes are # comments, because the AI model would read a text in quotes
class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")  # refuse fields that we don't know


# What the model says about one requirement: {"id": "M2", "status": "met"}
class RequirementAnswer(StrictModel):
    id: str
    status: Literal["met", "met_by_partner", "not_met", "unclear"]


# One rule that supports the answer, word for word
class RuleQuote(StrictModel):
    rule_id: str
    quote: str = Field(description="Words copied exactly from the rule")


class FinalAnswer(StrictModel):
    """Hand in the finished answer, on its own. It is compared with your tool results and comes back if something is wrong."""

    decision: Literal["bid", "bid_with_partner", "raise_price", "no_bid", "ask_first"]
    summary: str = Field(description="Two to four short, simple sentences with the main reasons.")
    requirements: list[RequirementAnswer]
    quotes: list[RuleQuote]
    cost_id: str = Field(description='The calculation you rely on, such as C1, or "" if there is none.')
    partner_id: str = Field(description='The chosen partner, or "".')
    risks: list[str]
    questions: list[str] = Field(description="Questions for the agency. Needed for ask_first.")
    next_steps: list[str]
