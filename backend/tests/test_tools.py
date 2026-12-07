"""Tests of the four tools on the real data. Expected values were worked out from the CSVs, without the app."""

import json
from datetime import date
from typing import get_args

import pytest
from pydantic import ValidationError

from app.tools import schemas as tool_schemas
from app.tools.currency_converter import ExchangeRateError
from app.tools.currency_tool import convert_currency
from app.tools.schemas import ConversionQuery, InvoiceFilters, InvoiceQuery, SpendQuery, VendorQuery

CONVERTED_NOTE = "Converted to EUR at ECB rates"
CREDIT_NOTES_NOTE = "Net of credit notes"


# Inputs


@pytest.mark.parametrize(
    ("literal", "column"),
    [
        (tool_schemas.Vendor, "vendor_name"),
        (tool_schemas.Country, "country"),
        (tool_schemas.Category, "category"),
        (tool_schemas.VendorStatus, "vendor_status"),
        (tool_schemas.CostCenter, "cost_center"),
        (tool_schemas.Approver, "approved_by"),
        (tool_schemas.InvoiceCurrency, "currency"),
    ],
)
def test_allowed_values_match_the_data(invoices, literal, column):
    allowed_values = set(get_args(literal))
    data_values = set(invoices[column].dropna())

    assert allowed_values == data_values


@pytest.mark.parametrize("arguments", [{"country": ["Atlantis"]}, {"unknown_filter": 1}])
def test_rejects_invalid_filters(arguments):
    with pytest.raises(ValidationError):
        InvoiceFilters(**arguments)


# Filters


@pytest.mark.parametrize(
    ("filters", "invoice_count", "total_eur"),
    [
        ({}, 140, 6886631.10),
        ({"vendor": ["Helix Consulting AG"]}, 14, 572744.41),
        ({"country": ["Spain"]}, 49, 2631938.81),
        ({"country": ["Spain", "Germany"]}, 64, 3385410.51),
        ({"vendor_status": ["INACTIVE", "ON_HOLD"]}, 29, 1500384.49),
        ({"approved_by": ["j.smith"]}, 24, 1092652.58),
        ({"currency": ["GBP"]}, 27, 1377108.82),
        ({"date_to": "2025-01-31"}, 9, 428513.04),
        ({"date_from": "2025-03-21", "date_to": "2025-03-21"}, 1, 50827.14),
        ({"min_amount_eur": 50827.14, "max_amount_eur": 50827.14}, 1, 50827.14),
        ({"min_amount_eur": 250000.01}, 0, 0),
        ({"missing_po": True}, 21, 1131481.11),
        ({"missing_approver": True}, 25, 1057076.74),
        ({"missing_approver": False}, 115, 5829554.36),
        ({"missing_po": True, "missing_approver": True}, 3, 95678.33),
        ({"min_amount_eur": 50000.01, "missing_approver": True}, 9, 645777.47),
        ({"any_issue": ["missing_approver"]}, 25, 1057076.74),
        ({"any_issue": ["missing_po", "missing_approver"]}, 43, 2092879.52),
        ({"any_issue": ["missing_approver", "non_active_vendor"]}, 51, 2422957.20),
        ({"any_issue": ["missing_approver", "non_active_vendor"], "country": ["Spain"]}, 23, 1357520.01),
        ({"credit_notes": "only"}, 2, -78090.06),
        ({"vendor": ["Helix Consulting AG"], "credit_notes": "exclude"}, 12, 650834.47),
    ],
)
def test_filters(finance_data, filters, invoice_count, total_eur):
    result = finance_data.query_spend(SpendQuery(**filters))

    assert result.summary["invoice_count"] == invoice_count
    assert result.summary["total_eur"] == total_eur
    assert len(result.rows) == invoice_count


# query_spend


def test_top_5_vendors(finance_data):
    result = finance_data.query_spend(SpendQuery(group_by="vendor", top_n=5))

    groups = result.summary["groups"]
    ranking = [(group["group"], group["total_eur"]) for group in groups]
    assert ranking == [
        ("BioReagent Direct", 1131552.52),
        ("PharmaPrint Studios", 1084833.66),
        ("ClinSupply Iberia S.L.", 977202.81),
        ("Labtech Solutions GmbH", 753471.70),
        ("Quanta Cloud Services", 675042.79),
    ]


def test_top_n_totals_cover_all_invoices_but_rows_only_the_groups_shown(finance_data):
    result = finance_data.query_spend(SpendQuery(group_by="vendor", top_n=5))

    assert result.summary["total_eur"] == 6886631.10
    assert result.summary["groups"][0]["share_pct"] == 16.4
    assert len(result.rows) == 85


def test_group_totals(finance_data):
    result = finance_data.query_spend(SpendQuery(group_by="vendor_status"))

    assert result.summary["groups"][1] == {
        "group": "INACTIVE",
        "total_eur": 1084833.66,
        "invoice_count": 17,
        "average_eur": 63813.74,
        "share_pct": 15.8,
    }


def test_months_are_in_date_order(finance_data):
    result = finance_data.query_spend(SpendQuery(group_by="month"))

    groups = result.summary["groups"]
    assert len(groups) == 12
    assert groups[0]["group"] == "2025-01"
    assert groups[0]["total_eur"] == 428513.04
    assert groups[11]["group"] == "2025-12"


def test_top_months_are_by_spend(finance_data):
    result = finance_data.query_spend(SpendQuery(group_by="month", top_n=2))

    names = [group["group"] for group in result.summary["groups"]]
    assert names == ["2025-04", "2025-09"]


@pytest.mark.parametrize("group_by", ["vendor", "month"])
def test_groups_without_invoices(finance_data, group_by):
    result = finance_data.query_spend(SpendQuery(group_by=group_by, min_amount_eur=250000.01))

    assert result.summary == {"total_eur": 0, "invoice_count": 0, "average_eur": None, "groups": []}
    assert result.rows == []


# find_invoices


def test_finds_one_invoice(finance_data):
    result = finance_data.find_invoices(InvoiceQuery(invoice_number="INV-20005"))

    assert result.rows == [
        {
            "invoice_number": "INV-20005",
            "invoice_date": "2025-03-21",
            "vendor_id": "V-1005",
            "vendor_name": "Helix Consulting AG",
            "description": "Software licence renewal",
            "amount": 50827.14,
            "currency": "EUR",
            "cost_center": "CC-FIN-100",
            "po_number": "PO-79125",
            "approved_by": None,
            "country": "Switzerland",
            "category": "Consulting",
            "vendor_status": "ACTIVE",
            "amount_eur": 50827.14,
        }
    ]


def test_llm_gets_the_20_largest_invoices_and_the_evidence_all(finance_data):
    result = finance_data.find_invoices(InvoiceQuery(vendor_status=["INACTIVE", "ON_HOLD"]))

    assert result.summary["invoice_count"] == 29
    assert len(result.rows) == 29
    assert len(result.llm_rows) == 20
    assert result.llm_rows[0]["invoice_number"] == "INV-20006"


def test_unknown_invoice_number_is_an_empty_result(finance_data):
    result = finance_data.find_invoices(InvoiceQuery(invoice_number="INV-99999"))

    assert result.summary["invoice_count"] == 0
    assert result.rows == []


# Notes


@pytest.mark.parametrize(
    ("filters", "notes"),
    [
        ({}, [CONVERTED_NOTE, CREDIT_NOTES_NOTE]),
        ({"credit_notes": "exclude"}, [CONVERTED_NOTE]),
        ({"currency": ["EUR"]}, [CREDIT_NOTES_NOTE]),
        ({"currency": ["EUR"], "country": ["Spain"]}, []),
    ],
)
def test_notes_depend_on_the_invoices_used(finance_data, filters, notes):
    result = finance_data.find_invoices(InvoiceQuery(**filters))

    assert result.notes == notes


# list_vendors


def test_lists_all_vendors(finance_data):
    result = finance_data.list_vendors(VendorQuery())

    assert result.summary == {"vendor_count": 10}


def test_lists_vendors_that_are_not_active(finance_data):
    result = finance_data.list_vendors(VendorQuery(vendor_status=["INACTIVE", "ON_HOLD"]))

    names = [row["vendor_name"] for row in result.rows]
    assert names == ["PharmaPrint Studios", "Crown Travel Partners"]


# convert_currency


def test_converts_at_the_latest_rate(ecb_converter):
    query = ConversionQuery(amount=45000, from_currency="GBP", to_currency="EUR")

    result = convert_currency(query, ecb_converter)

    assert result.summary["converted_amount"] == 51570.02
    assert result.summary["rate_date"] == "2025-12-31"
    assert result.notes[0] == "ECB rate of 2025-12-31: 1 GBP = 1.146 EUR"


def test_converts_at_the_rate_of_a_date(ecb_converter):
    sunday = date(2025, 7, 27)
    query = ConversionQuery(amount=72794.45, from_currency="GBP", to_currency="EUR", rate_date=sunday)

    result = convert_currency(query, ecb_converter)

    assert result.summary["converted_amount"] == 83527.77
    assert result.summary["rate_date"] == "2025-07-25"


def test_currency_without_rates_is_an_error(ecb_converter):
    query = ConversionQuery(amount=100, from_currency="XYZ", to_currency="EUR")

    with pytest.raises(ExchangeRateError, match="XYZ"):
        convert_currency(query, ecb_converter)


# All


def test_results_can_be_sent_as_json(finance_data, ecb_converter):
    results = [
        finance_data.query_spend(SpendQuery(group_by="vendor")),
        finance_data.find_invoices(InvoiceQuery()),
        finance_data.list_vendors(VendorQuery()),
        convert_currency(ConversionQuery(amount=1, from_currency="USD", to_currency="EUR"), ecb_converter),
    ]

    for result in results:
        json.dumps([result.summary, result.rows], allow_nan=False)
