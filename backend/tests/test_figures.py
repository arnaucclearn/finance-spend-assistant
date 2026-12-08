from decimal import Decimal

import pytest

from app.answers.figures import find_figures


@pytest.mark.parametrize(
    ("text", "values"),
    [
        ("EUR 2,631,938.81 across 49 invoices", ["2631938.81", "49"]),
        ("about EUR 1.2M", ["1200000"]),
        ("about 1.2 million", ["1200000"]),
        ("GBP 45k", ["45000"]),
        ("EUR1500", ["1500"]),
        ("€60000.", ["60000"]),
        ("38.2% of spend", ["38.2"]),
        ("a credit note of EUR -52,749.39", ["52749.39"]),
        ("from 5,000.01 to 50,000", ["5000.01", "50000"]),
        ("EUR 2,025.50 and EUR 2026.78", ["2025.50", "2026.78"]),
    ],
)
def test_finds_figures(text, values):
    found_values = [figure.value for figure in find_figures(text)]
    expected_values = [Decimal(value) for value in values]

    assert found_values == expected_values


@pytest.mark.parametrize(
    "text",
    [
        "in 2025.",
        "on 2025-12-31",
        "on 31 December 2025",
        "on December 31, 2025",
        "on the 3rd of March",
        "in Q1",
        "policy §3.1 and section 4.1",
        "INV-20005, PO-79125, V-1005, CC-IT-550 and FIN-POL-014",
        "1. First\n2. Second",
        "The vendors are: 1) First. 2) Second.",
        "The rate of 31-Dec-2025",
    ],
)
def test_ignores_numbers_that_are_not_figures(text):
    assert find_figures(text) == []


@pytest.mark.parametrize(
    ("text", "source", "is_match"),
    [
        ("51,570.02", "51570.02", True),
        ("51,570", "51570.02", True),
        ("51,570.10", "51570.02", False),
        ("51,600", "51570.02", False),
        ("1.2M", "1151000", True),
        ("1.2M", "1249999.99", True),
        ("1.2M", "1250000", False),
        ("1.58M", "1576971.22", True),
        ("52k", "51570.02", True),
        ("29,534.55", "-29534.55", True),
        ("16.4%", "16.4", True),
        ("16%", "16.4", True),
    ],
)
def test_matches_at_the_precision_written(text, source, is_match):
    figure = find_figures(text)[0]

    assert figure.matches(Decimal(source)) == is_match
