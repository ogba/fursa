"""The shape of the tool inputs.

The MCP library turns these types into a JSON schema, and the schema goes to the AI model.
So the AI model reads every description here. Changing one changes how the agent behaves.

Annotated[str, Field(...)] means: a text, with a description for the model.
"""

from typing import Annotated

from pydantic import BaseModel, Field

TenderId = Annotated[str, Field(description="The tender, such as T-101")]
RequirementId = Annotated[str, Field(description="The requirement, such as M2")]
PartnerId = Annotated[str, Field(description='The partner, such as R1, or "" for no partner')]
RuleQuestion = Annotated[str, Field(description="A short question, in English or Arabic")]

ContractValue = Annotated[
    float,
    Field(description="In SAR, as the document gives it. 0 if the document gives none: then we work out our own price"),
]

RequirementQuotes = Annotated[
    list[str],
    Field(description="3 to 8 passages, each copied word for word from one place in the document, at most 50 words"),
]


# Example: {"role": "AI Engineer", "people": 2}. (No text in quotes here: the AI model would read it)
class RoleCount(BaseModel):
    role: str
    people: int = Field(description="Number of people")


# The same two fields, and also the months: {"role": "AI Engineer", "people": 2, "months": 6}
class RoleMonths(RoleCount):
    months: float
