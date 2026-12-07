"""Currency conversion with the ECB reference rates."""

import csv
from bisect import bisect_right
from dataclasses import dataclass
from datetime import date
from pathlib import Path

BASE_CURRENCY = "EUR"


class ExchangeRateError(ValueError):
    """There is no rate for the requested currency or date."""


@dataclass(frozen=True)
class Conversion:
    amount: float
    rate: float
    rate_date: date


class CurrencyConverter:
    """Converts amounts with the ECB rates of each publication date, given as units per 1 EUR."""

    def __init__(self, rates_by_date: dict[date, dict[str, float]]):
        self._rates_by_date = rates_by_date
        self._publication_dates = sorted(rates_by_date)

    def convert(
        self,
        amount: float,
        from_currency: str,
        to_currency: str,
        on_date: date | None = None,
    ) -> Conversion:
        """Convert an amount, rounded to cents, at the last rate published up to `on_date`.

        Without `on_date`, use the latest rate available.
        """
        rate_date = self._publication_date(on_date)
        from_rate = self._rate(from_currency, rate_date)
        to_rate = self._rate(to_currency, rate_date)
        rate = to_rate / from_rate
        converted_amount = round(amount * rate, 2)
        conversion = Conversion(amount=converted_amount, rate=rate, rate_date=rate_date)
        return conversion

    def _publication_date(self, on_date: date | None) -> date:
        if on_date is None:
            return self._publication_dates[-1]
        published_count = bisect_right(self._publication_dates, on_date)
        if published_count == 0:
            first_date = self._publication_dates[0]
            raise ExchangeRateError(f"No exchange rate for {on_date}: the first one is from {first_date}")
        return self._publication_dates[published_count - 1]

    def _rate(self, currency: str, rate_date: date) -> float:
        if currency == BASE_CURRENCY:
            return 1.0
        rates = self._rates_by_date[rate_date]
        if currency not in rates:
            raise ExchangeRateError(f"No exchange rate for currency {currency}")
        return rates[currency]


def load_currency_converter(path: Path) -> CurrencyConverter:
    """Load a CSV with a `date` column and one column per currency."""
    rates_by_date = {}
    with path.open(newline="") as file:
        reader = csv.DictReader(file)
        for row in reader:
            date_text = row.pop("date")
            rate_date = date.fromisoformat(date_text)
            rates_by_date[rate_date] = _parse_rates(row)
    converter = CurrencyConverter(rates_by_date)
    return converter


def _parse_rates(row: dict[str, str]) -> dict[str, float]:
    rates = {}
    for currency, rate in row.items():
        rates[currency] = float(rate)
    return rates
