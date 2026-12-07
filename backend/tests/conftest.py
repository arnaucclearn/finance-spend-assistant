"""Fixtures with the real data files. Tests never call the real LLM."""

import os
from pathlib import Path

import pytest

from app.policy import load_policy
from app.tools.currency_converter import load_currency_converter
from app.tools.finance_data import FinanceData, load_invoices, load_vendors

# Without a key, a test that calls the real LLM by mistake fails
os.environ["ANTHROPIC_API_KEY"] = ""

DATA_DIR = Path(__file__).parents[2] / "data"


@pytest.fixture(scope="session")
def invoices_path():
    path = DATA_DIR / "invoices_2025_clean.csv"
    return path


@pytest.fixture(scope="session")
def ecb_converter():
    rates_path = DATA_DIR / "ecb_rates_2025.csv"
    converter = load_currency_converter(rates_path)
    return converter


@pytest.fixture(scope="session")
def vendors():
    vendors_path = DATA_DIR / "vendor_master.csv"
    vendors = load_vendors(vendors_path)
    return vendors


@pytest.fixture(scope="session")
def invoices(invoices_path, vendors, ecb_converter):
    invoices = load_invoices(invoices_path, vendors, ecb_converter)
    return invoices


@pytest.fixture(scope="session")
def finance_data(invoices, vendors):
    finance_data = FinanceData(invoices, vendors)
    return finance_data


@pytest.fixture(scope="session")
def policy():
    policy_path = DATA_DIR / "procurement_policy.md"
    policy = load_policy(policy_path)
    return policy
