"""The tools as the LLM sees them: their definitions, and how to run one by name."""

from pydantic import BaseModel

from app.tools.currency_converter import CurrencyConverter
from app.tools.currency_tool import convert_currency
from app.tools.finance_data import FinanceData
from app.tools.schemas import ConversionQuery, InvoiceQuery, SpendQuery, ToolResult, VendorQuery


class Toolbox:
    def __init__(self, finance_data: FinanceData, converter: CurrencyConverter):
        self._finance_data = finance_data
        self._converter = converter

    def definitions(self) -> list[dict]:
        """The tools in the format of the Claude API."""
        query_spend = self._definition(
            "query_spend",
            "Get total spend in EUR, the number of invoices and their average, optionally by group with each "
            "group's share of the total. Use it for totals, rankings and comparisons.",
            SpendQuery,
        )
        find_invoices = self._definition(
            "find_invoices",
            "Find individual invoices. Returns the full count and total, but only the 20 largest invoices; the "
            "analyst sees all of them. Use it to look up one invoice or to find invoices with policy problems.",
            InvoiceQuery,
        )
        list_vendors = self._definition(
            "list_vendors",
            "List vendors with their country, category and status. It has no spend data.",
            VendorQuery,
        )
        convert = self._definition(
            "convert_currency",
            "Convert an amount between currencies at the ECB rate of a date. Use it for amounts in the question; "
            "invoice amounts are already in EUR.",
            ConversionQuery,
        )
        return [query_spend, find_invoices, list_vendors, convert]

    def run(self, name: str, arguments: dict) -> ToolResult:
        """Run a tool. Raise ValueError, with a message for the LLM, if the name or the arguments are not valid."""
        if name == "query_spend":
            spend_query = SpendQuery.model_validate(arguments)
            return self._finance_data.query_spend(spend_query)
        if name == "find_invoices":
            invoice_query = InvoiceQuery.model_validate(arguments)
            return self._finance_data.find_invoices(invoice_query)
        if name == "list_vendors":
            vendor_query = VendorQuery.model_validate(arguments)
            return self._finance_data.list_vendors(vendor_query)
        if name == "convert_currency":
            conversion_query = ConversionQuery.model_validate(arguments)
            return convert_currency(conversion_query, self._converter)
        raise ValueError(f"Unknown tool: {name}")

    def _definition(self, name: str, description: str, input_model: type[BaseModel]) -> dict:
        input_schema = input_model.model_json_schema()
        definition = {"name": name, "description": description, "input_schema": input_schema}
        return definition
