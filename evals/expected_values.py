"""Calculates the correct values from the data files, without using the app, so both cannot share the same mistake."""

import csv
from collections import defaultdict
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

DATA_DIR = Path(__file__).parents[1] / "data"
CENT = Decimal("0.01")


@dataclass(frozen=True)
class Invoice:
    number: str
    vendor: str
    country: str
    vendor_status: str
    amount_eur: Decimal
    has_po: bool
    has_approver: bool


@dataclass(frozen=True)
class ExpectedValues:
    top_vendors: list[str]
    top_vendor_totals: list[Decimal]
    spain_invoices: set[str]
    spain_total: Decimal
    germany_total: Decimal
    helix_invoices: set[str]
    helix_total: Decimal
    invoices_without_po_or_approver: set[str]
    non_active_vendors: list[str]
    active_vendors: list[str]
    non_active_vendor_invoices: set[str]
    latest_rate_date: str
    gbp_rate: Decimal
    gbp_45000_in_eur: Decimal


def calculate_expected_values() -> ExpectedValues:
    rates = _read_rates()
    vendors = _read_csv("vendor_master.csv")
    invoices = _read_invoices(vendors, rates)

    vendor_totals = _totals_by_vendor(invoices)
    top_vendors = sorted(vendor_totals, key=vendor_totals.get, reverse=True)[:5]
    top_vendor_totals = [vendor_totals[vendor] for vendor in top_vendors]

    spain = [invoice for invoice in invoices if invoice.country == "Spain"]
    germany = [invoice for invoice in invoices if invoice.country == "Germany"]
    helix = [invoice for invoice in invoices if invoice.vendor == "Helix Consulting AG"]
    without_both = [invoice for invoice in invoices if not invoice.has_po and not invoice.has_approver]
    non_active = [invoice for invoice in invoices if invoice.vendor_status != "ACTIVE"]

    active_vendors = [vendor["vendor_name"] for vendor in vendors if vendor["status"] == "ACTIVE"]
    non_active_vendors = [vendor["vendor_name"] for vendor in vendors if vendor["status"] != "ACTIVE"]

    latest_rate_date = max(rates)
    gbp_rate = Decimal(rates[latest_rate_date]["GBP"])
    gbp_45000_in_eur = _round(Decimal(45000) / gbp_rate)

    expected = ExpectedValues(
        top_vendors=top_vendors,
        top_vendor_totals=top_vendor_totals,
        spain_invoices=_numbers(spain),
        spain_total=_total(spain),
        germany_total=_total(germany),
        helix_invoices=_numbers(helix),
        helix_total=_total(helix),
        invoices_without_po_or_approver=_numbers(without_both),
        non_active_vendors=non_active_vendors,
        active_vendors=active_vendors,
        non_active_vendor_invoices=_numbers(non_active),
        latest_rate_date=latest_rate_date,
        gbp_rate=gbp_rate,
        gbp_45000_in_eur=gbp_45000_in_eur,
    )
    return expected


# Reading


def _read_csv(name: str) -> list[dict[str, str]]:
    path = DATA_DIR / name
    with path.open(encoding="utf-8", newline="") as file:
        rows = list(csv.DictReader(file))
    return rows


def _read_rates() -> dict[str, dict[str, str]]:
    """The rates of each date, as units per 1 EUR."""
    rates = {}
    for row in _read_csv("ecb_rates_2025.csv"):
        rates[row["date"]] = row
    return rates


def _read_invoices(vendors: list[dict], rates: dict[str, dict]) -> list[Invoice]:
    vendors_by_id = {vendor["vendor_id"]: vendor for vendor in vendors}
    invoices = []
    for row in _read_csv("invoices_2025_clean.csv"):
        vendor = vendors_by_id[row["vendor_id"]]
        invoice = Invoice(
            number=row["invoice_number"],
            vendor=vendor["vendor_name"],
            country=vendor["country"],
            vendor_status=vendor["status"],
            amount_eur=_amount_in_eur(row, rates),
            has_po=row["po_number"] != "",
            has_approver=row["approved_by"] != "",
        )
        invoices.append(invoice)
    return invoices


def _amount_in_eur(row: dict[str, str], rates: dict[str, dict]) -> Decimal:
    """The amount at the last rate published up to the invoice date."""
    amount = Decimal(row["amount"])
    if row["currency"] == "EUR":
        return amount
    rate_date = max(date for date in rates if date <= row["invoice_date"])
    rate = Decimal(rates[rate_date][row["currency"]])
    return _round(amount / rate)


# Calculations


def _round(amount: Decimal) -> Decimal:
    return amount.quantize(CENT)


def _total(invoices: list[Invoice]) -> Decimal:
    return sum((invoice.amount_eur for invoice in invoices), Decimal(0))


def _numbers(invoices: list[Invoice]) -> set[str]:
    return {invoice.number for invoice in invoices}


def _totals_by_vendor(invoices: list[Invoice]) -> dict[str, Decimal]:
    totals = defaultdict(Decimal)
    for invoice in invoices:
        totals[invoice.vendor] += invoice.amount_eur
    return totals
