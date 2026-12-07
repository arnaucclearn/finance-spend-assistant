"""Responses of the API."""

from pydantic import BaseModel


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
