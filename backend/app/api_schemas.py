"""Requests and responses of the API."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.answers.schemas import PolicyCitation

Basis = Literal["data", "policy", "both", "none"]


class CurrencySpend(BaseModel):
    currency: str
    invoice_count: int
    total_original: float
    total_eur: float


class StatusSpend(BaseModel):
    status: str
    invoice_count: int
    total_eur: float


class Summary(BaseModel):
    """Response of `GET /summary`."""

    total_spend_eur: float
    invoice_count: int
    by_currency: list[CurrencySpend]
    by_vendor_status: list[StatusSpend]
    notes: list[str]


class AskRequest(BaseModel):
    """Request of `POST /ask`."""

    model_config = ConfigDict(str_strip_whitespace=True)

    question: str = Field(min_length=1, max_length=500)


class DataEvidence(BaseModel):
    """A tool result that the answer cites, with all its rows."""

    result_id: str
    tool: str
    arguments: dict
    summary: dict
    notes: list[str]
    row_type: Literal["invoice", "vendor", "exchange_rate"]
    rows: list[dict]


class Evidence(BaseModel):
    policy: list[PolicyCitation]
    data: list[DataEvidence]


class AskResponse(BaseModel):
    """Response of `POST /ask`."""

    status: Literal["answered", "cannot_answer"]
    basis: Basis
    text: str
    suggestions: list[str]
    warnings: list[str]
    evidence: Evidence
