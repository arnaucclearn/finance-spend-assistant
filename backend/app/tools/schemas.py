"""Inputs and output of the tools offered to the LLM."""

from dataclasses import dataclass
from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

Vendor = Literal[
    "Labtech Solutions GmbH",
    "ClinSupply Iberia S.L.",
    "DataBridge Analytics Ltd",
    "MedPack Logistics BV",
    "Helix Consulting AG",
    "PharmaPrint Studios",
    "Quanta Cloud Services",
    "BioReagent Direct",
    "Stellar Facilities Mgmt",
    "Crown Travel Partners",
]
Country = Literal["France", "Germany", "Ireland", "Netherlands", "Spain", "Switzerland", "UK"]
Category = Literal[
    "Clinical Supplies",
    "Consulting",
    "Facilities",
    "IT Services",
    "Lab Consumables",
    "Lab Equipment",
    "Logistics",
    "Marketing Services",
    "Travel",
]
VendorStatus = Literal["ACTIVE", "INACTIVE", "ON_HOLD"]
CostCenter = Literal["CC-COM-440", "CC-FIN-100", "CC-IT-550", "CC-OPS-330", "CC-RND-210"]
Approver = Literal["a.kowalski", "j.smith", "l.chen", "m.garcia", "r.okafor"]
InvoiceCurrency = Literal["EUR", "GBP", "USD"]
Issue = Literal["missing_po", "missing_approver", "non_active_vendor"]
GroupBy = Literal["none", "vendor", "country", "category", "vendor_status", "cost_center", "currency", "month"]

CURRENCY_CODE_PATTERN = r"^[A-Z]{3}$"


class ToolInput(BaseModel):
    model_config = ConfigDict(extra="forbid")


class InvoiceFilters(ToolInput):
    """Filters shared by the invoice tools. An invoice must meet all of them."""

    vendor: list[Vendor] | None = None
    country: list[Country] | None = Field(None, description="Country of the vendor")
    category: list[Category] | None = Field(None, description="Category of the vendor")
    vendor_status: list[VendorStatus] | None = None
    cost_center: list[CostCenter] | None = None
    approved_by: list[Approver] | None = None
    currency: list[InvoiceCurrency] | None = Field(None, description="Original currency of the invoice")
    date_from: date | None = Field(None, description="First invoice date, included")
    date_to: date | None = Field(None, description="Last invoice date, included")
    min_amount_eur: float | None = Field(None, description="Minimum amount in EUR, included")
    max_amount_eur: float | None = Field(None, description="Maximum amount in EUR, included")
    missing_po: bool | None = Field(None, description="True: only without a PO. False: only with one")
    missing_approver: bool | None = Field(None, description="True: only without an approver. False: only with one")
    any_issue: list[Issue] | None = Field(
        None,
        description="Invoices with at least one of these problems. To require several at once, use the other filters",
    )
    credit_notes: Literal["include", "exclude", "only"] = Field("include", description="Negative amounts")


class SpendQuery(InvoiceFilters):
    """Input of `query_spend`."""

    group_by: GroupBy = "none"
    top_n: int | None = Field(None, ge=1, description="Return only the groups with the highest spend")


class InvoiceQuery(InvoiceFilters):
    """Input of `find_invoices`."""

    invoice_number: str | None = Field(None, description="For example INV-20001")


class VendorQuery(ToolInput):
    """Input of `list_vendors`."""

    country: list[Country] | None = None
    category: list[Category] | None = None
    vendor_status: list[VendorStatus] | None = None


class ConversionQuery(ToolInput):
    """Input of `convert_currency`."""

    amount: float
    from_currency: str = Field(pattern=CURRENCY_CODE_PATTERN)
    to_currency: str = Field(pattern=CURRENCY_CODE_PATTERN)
    rate_date: date | None = Field(None, description="Omit it to use the latest rate available")


@dataclass(frozen=True)
class ToolResult:
    """Output of a tool: `summary`, `notes` and `llm_rows` go to the LLM, and `rows` is the full evidence."""

    summary: dict
    notes: list[str]
    row_type: Literal["invoice", "vendor", "exchange_rate"]
    rows: list[dict]
    llm_rows: list[dict]
