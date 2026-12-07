"""Invoice and vendor data, and the tools that query it. All pandas code lives in this module."""

import json
from pathlib import Path

import pandas as pd

from app.api_schemas import CurrencySpend, StatusSpend, Summary
from app.tools.currency_converter import BASE_CURRENCY, CurrencyConverter
from app.tools.schemas import InvoiceFilters, InvoiceQuery, SpendQuery, ToolResult, VendorQuery

MAX_LLM_INVOICES = 20

GROUP_COLUMNS = {
    "vendor": "vendor_name",
    "country": "country",
    "category": "category",
    "vendor_status": "vendor_status",
    "cost_center": "cost_center",
    "currency": "currency",
}


# Loading


def load_vendors(path: Path) -> pd.DataFrame:
    vendors = pd.read_csv(path)
    vendors = vendors.rename(columns={"status": "vendor_status"})
    return vendors


def load_invoices(path: Path, vendors: pd.DataFrame, converter: CurrencyConverter) -> pd.DataFrame:
    """Load the invoices with their EUR amount and their vendor's country, category and status."""
    invoices = pd.read_csv(path, parse_dates=["invoice_date"])
    invoices = _add_vendor_details(invoices, vendors)
    invoices["amount_eur"] = _amounts_in_eur(invoices, converter)
    return invoices


def _add_vendor_details(invoices: pd.DataFrame, vendors: pd.DataFrame) -> pd.DataFrame:
    _check_vendors_exist(invoices, vendors)
    vendor_details = vendors[["vendor_id", "country", "category", "vendor_status"]]
    joined = invoices.merge(vendor_details, on="vendor_id", how="left", validate="many_to_one")
    return joined


def _check_vendors_exist(invoices: pd.DataFrame, vendors: pd.DataFrame) -> None:
    is_known = invoices["vendor_id"].isin(vendors["vendor_id"])
    unknown_ids = invoices.loc[~is_known, "vendor_id"].unique()
    if len(unknown_ids) > 0:
        unknown_list = ", ".join(unknown_ids)
        raise ValueError(f"Invoices from vendors missing in the vendor master: {unknown_list}")


def _amounts_in_eur(invoices: pd.DataFrame, converter: CurrencyConverter) -> list[float]:
    amounts = []
    for invoice in invoices.itertuples():
        invoice_date = invoice.invoice_date.date()
        conversion = converter.convert(invoice.amount, invoice.currency, BASE_CURRENCY, invoice_date)
        amounts.append(conversion.amount)
    return amounts


# Tools


class FinanceData:
    """The invoices and vendors, with the tools that query them."""

    def __init__(self, invoices: pd.DataFrame, vendors: pd.DataFrame):
        self._invoices = invoices
        self._vendors = vendors

    def summarize(self) -> Summary:
        """Overview of all the invoices."""
        totals = self._spend_totals(self._invoices)
        by_currency = self._spend_by_currency()
        by_vendor_status = self._spend_by_vendor_status()
        notes = self._invoice_notes(self._invoices)
        summary = Summary(
            total_spend_eur=totals["total_eur"],
            invoice_count=totals["invoice_count"],
            by_currency=by_currency,
            by_vendor_status=by_vendor_status,
            notes=notes,
        )
        return summary

    def query_spend(self, query: SpendQuery) -> ToolResult:
        """Total spend of the matching invoices, optionally by group."""
        invoices = self._filter_invoices(query)
        summary = self._spend_totals(invoices)
        notes = self._invoice_notes(invoices)
        if query.group_by != "none":
            group_names = self._group_names(invoices, query.group_by)
            groups = self._spend_by_group(invoices, group_names, query)
            summary["groups"] = groups
            invoices = self._invoices_in_groups(invoices, group_names, groups)
        rows = self._to_rows(invoices)
        result = ToolResult(summary=summary, notes=notes, row_type="invoice", rows=rows, llm_rows=[])
        return result

    def find_invoices(self, query: InvoiceQuery) -> ToolResult:
        """The matching invoices, largest first. The LLM only gets the first ones."""
        invoices = self._filter_invoices(query)
        if query.invoice_number is not None:
            invoices = invoices[invoices["invoice_number"] == query.invoice_number]
        invoices = invoices.sort_values("amount_eur", ascending=False)
        summary = self._spend_totals(invoices)
        notes = self._invoice_notes(invoices)
        rows = self._to_rows(invoices)
        llm_rows = rows[:MAX_LLM_INVOICES]
        result = ToolResult(summary=summary, notes=notes, row_type="invoice", rows=rows, llm_rows=llm_rows)
        return result

    def list_vendors(self, query: VendorQuery) -> ToolResult:
        """The matching vendors."""
        vendors = self._vendors
        vendors = self._keep_values(vendors, "country", query.country)
        vendors = self._keep_values(vendors, "category", query.category)
        vendors = self._keep_values(vendors, "vendor_status", query.vendor_status)
        rows = self._to_rows(vendors)
        summary = {"vendor_count": len(rows)}
        result = ToolResult(summary=summary, notes=[], row_type="vendor", rows=rows, llm_rows=rows)
        return result

    # Filters

    def _filter_invoices(self, filters: InvoiceFilters) -> pd.DataFrame:
        invoices = self._keep_values(self._invoices, "vendor_name", filters.vendor)
        invoices = self._keep_values(invoices, "country", filters.country)
        invoices = self._keep_values(invoices, "category", filters.category)
        invoices = self._keep_values(invoices, "vendor_status", filters.vendor_status)
        invoices = self._keep_values(invoices, "cost_center", filters.cost_center)
        invoices = self._keep_values(invoices, "approved_by", filters.approved_by)
        invoices = self._keep_values(invoices, "currency", filters.currency)
        invoices = self._keep_dates(invoices, filters)
        invoices = self._keep_amounts(invoices, filters)
        invoices = self._keep_missing(invoices, "po_number", filters.missing_po)
        invoices = self._keep_missing(invoices, "approved_by", filters.missing_approver)
        invoices = self._keep_any_issue(invoices, filters.any_issue)
        invoices = self._keep_credit_notes(invoices, filters.credit_notes)
        return invoices

    def _keep_values(self, table: pd.DataFrame, column: str, values: list[str] | None) -> pd.DataFrame:
        if values is None:
            return table
        is_match = table[column].isin(values)
        return table[is_match]

    def _keep_dates(self, invoices: pd.DataFrame, filters: InvoiceFilters) -> pd.DataFrame:
        if filters.date_from is not None:
            first_date = pd.Timestamp(filters.date_from)
            invoices = invoices[invoices["invoice_date"] >= first_date]
        if filters.date_to is not None:
            last_date = pd.Timestamp(filters.date_to)
            invoices = invoices[invoices["invoice_date"] <= last_date]
        return invoices

    def _keep_amounts(self, invoices: pd.DataFrame, filters: InvoiceFilters) -> pd.DataFrame:
        if filters.min_amount_eur is not None:
            invoices = invoices[invoices["amount_eur"] >= filters.min_amount_eur]
        if filters.max_amount_eur is not None:
            invoices = invoices[invoices["amount_eur"] <= filters.max_amount_eur]
        return invoices

    def _keep_missing(self, invoices: pd.DataFrame, column: str, missing: bool | None) -> pd.DataFrame:
        if missing is None:
            return invoices
        is_missing = invoices[column].isna()
        return invoices[is_missing == missing]

    def _keep_any_issue(self, invoices: pd.DataFrame, issues: list[str] | None) -> pd.DataFrame:
        """Keep the invoices with at least one of the issues."""
        if issues is None:
            return invoices
        has_any_issue = pd.Series(False, index=invoices.index)
        for issue in issues:
            has_any_issue = has_any_issue | self._has_issue(invoices, issue)
        return invoices[has_any_issue]

    def _has_issue(self, invoices: pd.DataFrame, issue: str) -> pd.Series:
        if issue == "missing_po":
            return invoices["po_number"].isna()
        if issue == "missing_approver":
            return invoices["approved_by"].isna()
        return invoices["vendor_status"] != "ACTIVE"

    def _keep_credit_notes(self, invoices: pd.DataFrame, credit_notes: str) -> pd.DataFrame:
        is_credit_note = invoices["amount_eur"] < 0
        if credit_notes == "only":
            return invoices[is_credit_note]
        if credit_notes == "exclude":
            return invoices[~is_credit_note]
        return invoices

    # Calculations

    def _spend_totals(self, invoices: pd.DataFrame) -> dict:
        total = float(invoices["amount_eur"].sum())
        invoice_count = len(invoices)
        average = None
        if invoice_count > 0:
            average = round(total / invoice_count, 2)
        totals = {"total_eur": round(total, 2), "invoice_count": invoice_count, "average_eur": average}
        return totals

    def _group_names(self, invoices: pd.DataFrame, group_by: str) -> pd.Series:
        """Return the name of the group each invoice belongs to."""
        if group_by == "month":
            return invoices["invoice_date"].dt.strftime("%Y-%m")
        column = GROUP_COLUMNS[group_by]
        return invoices[column]

    def _spend_by_group(self, invoices: pd.DataFrame, group_names: pd.Series, query: SpendQuery) -> list[dict]:
        """Return the groups by highest spend, or by date for all the months."""
        overall_total = invoices["amount_eur"].sum()
        groups = []
        for name, group_invoices in invoices.groupby(group_names):
            group = {"group": name}
            group.update(self._spend_totals(group_invoices))
            group["share_pct"] = self._share_pct(group["total_eur"], overall_total)
            groups.append(group)
        is_timeline = query.group_by == "month" and query.top_n is None
        if not is_timeline:
            groups.sort(key=self._group_total, reverse=True)
        return groups[: query.top_n]

    def _group_total(self, group: dict) -> float:
        return group["total_eur"]

    def _share_pct(self, total: float, overall_total: float) -> float | None:
        if overall_total == 0:
            return None
        share = float(total / overall_total * 100)
        return round(share, 1)

    def _invoices_in_groups(self, invoices: pd.DataFrame, group_names: pd.Series, groups: list[dict]) -> pd.DataFrame:
        kept_names = []
        for group in groups:
            kept_names.append(group["group"])
        is_kept = group_names.isin(kept_names)
        return invoices[is_kept]

    # Summary

    def _spend_by_currency(self) -> list[CurrencySpend]:
        breakdown = []
        for currency, invoices in self._invoices.groupby("currency"):
            totals = self._spend_totals(invoices)
            total_original = float(invoices["amount"].sum())
            spend = CurrencySpend(
                currency=currency,
                invoice_count=totals["invoice_count"],
                total_original=round(total_original, 2),
                total_eur=totals["total_eur"],
            )
            breakdown.append(spend)
        return breakdown

    def _spend_by_vendor_status(self) -> list[StatusSpend]:
        breakdown = []
        for status, invoices in self._invoices.groupby("vendor_status"):
            totals = self._spend_totals(invoices)
            spend = StatusSpend(
                status=status,
                invoice_count=totals["invoice_count"],
                total_eur=totals["total_eur"],
            )
            breakdown.append(spend)
        return breakdown

    # Output

    def _invoice_notes(self, invoices: pd.DataFrame) -> list[str]:
        """Return the assumptions behind the totals of these invoices."""
        notes = []
        has_foreign_currency = (invoices["currency"] != BASE_CURRENCY).any()
        if has_foreign_currency:
            notes.append("Converted to EUR at ECB rates")
        has_credit_notes = (invoices["amount_eur"] < 0).any()
        if has_credit_notes:
            notes.append("Net of credit notes")
        return notes

    def _to_rows(self, table: pd.DataFrame) -> list[dict]:
        """Return the table as JSON-ready rows, with ISO dates and None for missing values."""
        if "invoice_date" in table.columns:
            dates = table["invoice_date"].dt.strftime("%Y-%m-%d")
            table = table.assign(invoice_date=dates)
        table_json = table.to_json(orient="records")
        rows = json.loads(table_json)
        return rows


def load_finance_data(invoices_path: Path, vendors_path: Path, converter: CurrencyConverter) -> FinanceData:
    vendors = load_vendors(vendors_path)
    invoices = load_invoices(invoices_path, vendors, converter)
    finance_data = FinanceData(invoices, vendors)
    return finance_data
