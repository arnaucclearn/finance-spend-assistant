"""Tests of the API on the real data. Expected values were worked out from the CSVs, without the app."""

import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture
def client():
    client = TestClient(app)
    return client


def test_summary(client):
    response = client.get("/summary")

    assert response.status_code == 200
    assert response.json() == {
        "total_spend_eur": 6886631.10,
        "invoice_count": 140,
        "by_currency": [
            {"currency": "EUR", "invoice_count": 89, "total_original": 4493726.12, "total_eur": 4493726.12},
            {"currency": "GBP", "invoice_count": 27, "total_original": 1182251.02, "total_eur": 1377108.82},
            {"currency": "USD", "invoice_count": 24, "total_original": 1150445.53, "total_eur": 1015796.16},
        ],
        "by_vendor_status": [
            {"status": "ACTIVE", "invoice_count": 111, "total_eur": 5386246.61},
            {"status": "INACTIVE", "invoice_count": 17, "total_eur": 1084833.66},
            {"status": "ON_HOLD", "invoice_count": 12, "total_eur": 415550.83},
        ],
        "notes": ["Converted to EUR at ECB rates", "Net of credit notes"],
    }
