from fastapi.testclient import TestClient

from api.index import app

client = TestClient(app)


def test_calculate_ok() -> None:
    response = client.post("/api/calculate", json={"annual_income": "3000000"})
    assert response.status_code == 200
    body = response.json()
    assert set(body) == {
        "gross_income_ngn",
        "rent_relief",
        "total_deductions",
        "taxable_income",
        "bands",
        "total_tax",
        "effective_rate",
        "monthly_tax",
        "rules_verified",
        "tax_year",
    }
    assert body["total_tax"] == "330000.00"
    assert body["monthly_tax"] == "27500.00"
    assert body["effective_rate"] == "0.110000"
    assert body["rules_verified"] is True
    assert body["tax_year"] == 2026


def test_money_fields_are_strings() -> None:
    body = client.post("/api/calculate", json={"annual_income": 3_000_000}).json()
    for key in ("gross_income_ngn", "rent_relief", "total_deductions", "taxable_income"):
        assert isinstance(body[key], str)
    for band in body["bands"]:
        assert isinstance(band["tax"], str)
        assert isinstance(band["taxable_amount"], str)
        assert isinstance(band["rate"], str)
        assert isinstance(band["lower"], str)
    assert body["bands"][-1]["upper"] is None


def test_usd_request() -> None:
    response = client.post(
        "/api/calculate",
        json={"annual_income": "10000", "currency": "USD", "usd_rate": "1500"},
    )
    assert response.status_code == 200
    assert response.json()["total_tax"] == "2580000.00"


def test_invalid_input_returns_422() -> None:
    for payload in (
        {"annual_income": "-5"},
        {"annual_income": "1000", "currency": "USD"},
        {"currency": "NGN"},
    ):
        assert client.post("/api/calculate", json=payload).status_code == 422
