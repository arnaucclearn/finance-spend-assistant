"""The API. The data is loaded once, when the app starts."""

from pathlib import Path

from fastapi import FastAPI

from app.api_schemas import Summary
from app.tools.currency_converter import load_currency_converter
from app.tools.finance_data import load_finance_data

DATA_DIR = Path(__file__).parents[2] / "data"
INVOICES_PATH = DATA_DIR / "invoices_2025_clean.csv"
VENDORS_PATH = DATA_DIR / "vendor_master.csv"
RATES_PATH = DATA_DIR / "ecb_rates_2025.csv"

converter = load_currency_converter(RATES_PATH)
finance_data = load_finance_data(INVOICES_PATH, VENDORS_PATH, converter)

app = FastAPI(title="Finance spend assistant")


@app.get("/summary")
def get_summary() -> Summary:
    """Total spend, by currency and by vendor status."""
    summary = finance_data.summarize()
    return summary
