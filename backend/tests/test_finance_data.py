"""Tests on the real data files. Expected values were worked out from the CSVs, without the app."""

import pytest

from app.tools.finance_data import load_invoices


def _get_invoice(invoices, invoice_number):
    matches = invoices[invoices["invoice_number"] == invoice_number]
    return matches.iloc[0]


def test_loads_every_invoice_and_vendor(invoices, vendors):
    assert len(invoices) == 140
    assert len(vendors) == 10


def test_adds_the_vendor_details(invoices):
    invoice = _get_invoice(invoices, "INV-20001")

    assert invoice["vendor_name"] == "ClinSupply Iberia S.L."
    assert invoice["country"] == "Spain"
    assert invoice["category"] == "Clinical Supplies"
    assert invoice["vendor_status"] == "ACTIVE"


@pytest.mark.parametrize(
    ("invoice_number", "amount_eur"),
    [
        ("INV-20001", 21344.84),  # EUR: unchanged
        ("INV-20014", 30545.81),  # USD 33,774.50 at 1.1057
        ("INV-20089", 26827.36),  # GBP 23,251.27 at 0.8667
        ("INV-20034", 83527.77),  # GBP 72,794.45 on a Sunday: Friday's 0.8715
        ("INV-20096", -25340.67),  # credit note, USD -29,534.55 at 1.1655
    ],
)
def test_converts_amounts_to_eur(invoices, invoice_number, amount_eur):
    invoice = _get_invoice(invoices, invoice_number)

    assert invoice["amount_eur"] == amount_eur


def test_keeps_the_original_amount(invoices):
    invoice = _get_invoice(invoices, "INV-20014")

    assert invoice["amount"] == 33774.50
    assert invoice["currency"] == "USD"


def test_keeps_missing_values_empty(invoices):
    assert invoices["po_number"].isna().sum() == 21
    assert invoices["approved_by"].isna().sum() == 25


def test_invoice_from_an_unknown_vendor_is_an_error(invoices_path, vendors, ecb_converter):
    other_vendors = vendors[vendors["vendor_id"] != "V-1002"]

    with pytest.raises(ValueError, match="V-1002"):
        load_invoices(invoices_path, other_vendors, ecb_converter)
