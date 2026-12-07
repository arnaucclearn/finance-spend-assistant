"""The tool that converts an amount between currencies."""

from app.tools.currency_converter import CurrencyConverter
from app.tools.schemas import ConversionQuery, ToolResult

APPROXIMATE_NOTE = "Approximate: an invoice uses the rate on its own date, and a spend total combines many dates"


def convert_currency(query: ConversionQuery, converter: CurrencyConverter) -> ToolResult:
    """Convert an amount, stating the rate and its date. Raise ExchangeRateError if there is no rate."""
    conversion = converter.convert(query.amount, query.from_currency, query.to_currency, query.rate_date)
    rate = float(f"{conversion.rate:.6g}")  # 6 significant digits
    rate_date = conversion.rate_date.isoformat()
    summary = {
        "amount": query.amount,
        "from_currency": query.from_currency,
        "converted_amount": conversion.amount,
        "to_currency": query.to_currency,
        "rate": rate,
        "rate_date": rate_date,
    }
    rate_note = f"ECB rate of {rate_date}: 1 {query.from_currency} = {rate} {query.to_currency}"
    notes = [rate_note, APPROXIMATE_NOTE]
    rows = [summary]
    result = ToolResult(summary=summary, notes=notes, row_type="exchange_rate", rows=rows, llm_rows=[])
    return result
