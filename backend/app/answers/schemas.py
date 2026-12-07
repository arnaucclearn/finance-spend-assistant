"""Final output of the LLM.

The field order matters: the LLM writes them one after the other, so it chooses the evidence before writing the text.
"""

from typing import Literal

from pydantic import BaseModel, Field, model_validator


class PolicyCitation(BaseModel):
    section: str = Field(pattern=r"^§\d+(\.\d+)?$")
    quote: str = Field(min_length=20, max_length=300)


class Answer(BaseModel):
    answer_type: Literal["answer"]
    result_ids: list[str]
    policy_citations: list[PolicyCitation]
    text_answer: str = Field(min_length=1)

    @model_validator(mode="after")
    def _check_has_evidence(self):
        has_evidence = len(self.result_ids) > 0 or len(self.policy_citations) > 0
        if not has_evidence:
            raise ValueError("An answer must cite at least one tool result or policy section")
        return self


class CannotAnswer(BaseModel):
    answer_type: Literal["cannot_answer"]
    result_ids: list[str]
    policy_citations: list[PolicyCitation]
    reason: str = Field(min_length=1)
    suggestions: list[str]


class LLMOutput(BaseModel):
    """What the LLM returns. The API needs an object at the top level, so this one wraps the two kinds of answer."""

    answer: Answer | CannotAnswer = Field(discriminator="answer_type")
