from datetime import date

import pytest

from app.tools.currency_converter import CurrencyConverter, ExchangeRateError

THURSDAY = date(2025, 1, 2)
FRIDAY = date(2025, 1, 3)
SUNDAY = date(2025, 1, 5)
MONDAY = date(2025, 1, 6)


@pytest.fixture
def converter():
    rates_by_date = {
        THURSDAY: {"GBP": 0.5, "USD": 2.0},
        FRIDAY: {"GBP": 0.8, "USD": 1.6},
        MONDAY: {"GBP": 0.9, "USD": 1.2},
    }
    converter = CurrencyConverter(rates_by_date)
    return converter


def test_converts_to_eur_at_the_rate_of_the_date(converter):
    conversion = converter.convert(100, "GBP", "EUR", THURSDAY)

    assert conversion.amount == 200
    assert conversion.rate_date == THURSDAY


def test_converts_from_eur(converter):
    conversion = converter.convert(100, "EUR", "GBP", THURSDAY)

    assert conversion.amount == 50


def test_converts_between_two_foreign_currencies(converter):
    conversion = converter.convert(100, "GBP", "USD", THURSDAY)

    assert conversion.amount == 400
    assert conversion.rate == 4


def test_eur_to_eur_does_not_change_the_amount(converter):
    conversion = converter.convert(123.45, "EUR", "EUR", THURSDAY)

    assert conversion.amount == 123.45


def test_weekend_uses_the_last_published_rate(converter):
    conversion = converter.convert(100, "GBP", "EUR", SUNDAY)

    assert conversion.amount == 125
    assert conversion.rate_date == FRIDAY


def test_without_a_date_uses_the_latest_rate(converter):
    conversion = converter.convert(90, "GBP", "EUR")

    assert conversion.amount == 100
    assert conversion.rate_date == MONDAY


def test_rounds_to_cents(converter):
    conversion = converter.convert(100, "GBP", "EUR", MONDAY)

    assert conversion.amount == 111.11


def test_unknown_currency_is_an_error(converter):
    with pytest.raises(ExchangeRateError, match="XYZ"):
        converter.convert(100, "XYZ", "EUR", THURSDAY)


def test_date_before_the_first_rate_is_an_error(converter):
    with pytest.raises(ExchangeRateError, match="2025-01-01"):
        converter.convert(100, "GBP", "EUR", date(2025, 1, 1))
