"""Final output of the LLM.

The field order matters: the LLM writes them one after the other, so it reasons first and writes the text
after choosing the evidence.
"""

from typing import Annotated, Literal

from pydantic import BaseModel, Field, model_validator


class PolicyCitation(BaseModel):
    section: str = Field(pattern=r"^§\d+(\.\d+)?$")
    quote: str = Field(min_length=20, max_length=300)


class Answer(BaseModel):
    reasoning: str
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
    reasoning: str
    answer_type: Literal["cannot_answer"]
    result_ids: list[str]
    policy_citations: list[PolicyCitation]
    reason: str = Field(min_length=1)
    suggestions: list[str]


LLMAnswer = Annotated[Answer | CannotAnswer, Field(discriminator="answer_type")]
