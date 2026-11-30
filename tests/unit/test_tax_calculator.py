from decimal import Decimal

import pytest
from pydantic import ValidationError

from core.tax.calculator import Currency, TaxInput, calculate

D = Decimal

# (gross income, expected total tax), computed by hand from the draft bands:
# 0-800k @0, 800k-3M @15%, 3M-12M @18%, 12M-25M @21%, 25M-50M @23%, >50M @25%.
# Cumulative tax at each boundary: 0, 330,000, 1,950,000, 4,680,000, 10,430,000.
TAX_TABLE = [
    ("0", "0"),
    ("800000", "0"),
    ("800001", "0.15"),
    ("3000000", "330000"),
    ("12000000", "1950000"),
    ("25000000", "4680000"),
    ("50000000", "10430000"),
    ("60000000", "12930000"),
    # One naira either side of each boundary.
    ("799999", "0"),
    ("2999999", "329999.85"),  # 330,000 - 0.15
    ("3000001", "330000.18"),  # 330,000 + 0.18
    ("11999999", "1949999.82"),  # 1,950,000 - 0.18
    ("12000001", "1950000.21"),  # 1,950,000 + 0.21
    ("24999999", "4679999.79"),  # 4,680,000 - 0.21
    ("25000001", "4680000.23"),  # 4,680,000 + 0.23
    ("49999999", "10429999.77"),  # 10,430,000 - 0.23
    ("50000001", "10430000.25"),  # 10,430,000 + 0.25
]


def tax(**kwargs: object) -> Decimal:
    return calculate(TaxInput.model_validate(kwargs)).total_tax


@pytest.mark.parametrize(("income", "expected"), TAX_TABLE)
def test_tax_table(income: str, expected: str) -> None:
    assert tax(annual_income=D(income)) == D(expected)


@pytest.mark.parametrize(
    ("rent", "relief", "expected_tax"),
    [
        ("1000000", "200000", "300000"),  # below cap: 20% of rent; taxable 2.8M
        ("2500000", "500000", "255000"),  # exactly at cap; taxable 2.5M
        ("5000000", "500000", "255000"),  # above cap stays at cap
        ("0", "0", "330000"),
    ],
)
def test_rent_relief(rent: str, relief: str, expected_tax: str) -> None:
    result = calculate(TaxInput(annual_income=D(3_000_000), annual_rent=D(rent)))
    assert result.rent_relief == D(relief)
    assert result.total_tax == D(expected_tax)


def test_all_deductions_reduce_taxable_income() -> None:
    result = calculate(
        TaxInput(
            annual_income=D(3_000_000),
            pension=D(240_000),
            nhf=D(75_000),
            nhis=D(50_000),
            other_deductions=D(35_000),
        )
    )
    assert result.total_deductions == D(400_000)
    assert result.taxable_income == D(2_600_000)
    assert result.total_tax == D(270_000)  # (2.6M - 800k) * 15%


def test_deductions_exceeding_income_give_zero_tax() -> None:
    result = calculate(TaxInput(annual_income=D(1_000_000), pension=D(2_000_000)))
    assert result.taxable_income == D(0)
    assert result.total_tax == D(0)
    assert result.monthly_tax == D(0)


def test_usd_is_converted_at_the_given_rate() -> None:
    result = calculate(TaxInput(annual_income=D(10_000), currency=Currency.USD, usd_rate=D(1500)))
    assert result.gross_income_ngn == D(15_000_000)
    assert result.total_tax == D(2_580_000)  # 1,950,000 + 3M * 21%


def test_usd_deductions_are_converted_too() -> None:
    result = calculate(
        TaxInput(
            annual_income=D(10_000),
            currency=Currency.USD,
            usd_rate=D(1500),
            annual_rent=D(2_000),  # 3,000,000 NGN * 20% = 600,000, capped
        )
    )
    assert result.rent_relief == D(500_000)


@pytest.mark.parametrize(
    "payload",
    [
        {"annual_income": "1000", "currency": "USD"},
        {"annual_income": "1000", "currency": "USD", "usd_rate": "0"},
        {"annual_income": "1000", "currency": "NGN", "usd_rate": "1500"},
        {"annual_income": "-1"},
        {"annual_income": "1000", "pension": "-1"},
        {"annual_income": "1000", "annual_rent": "-0.01"},
        {"annual_income": "NaN"},
        {"annual_income": "Infinity"},
        {"annual_income": "1000", "currency": "EUR"},
        {},
    ],
)
def test_invalid_input_is_rejected(payload: dict[str, str]) -> None:
    with pytest.raises(ValidationError):
        TaxInput.model_validate(payload)


def test_effective_rate_and_monthly_tax() -> None:
    result = calculate(TaxInput(annual_income=D(3_000_000)))
    assert result.effective_rate == D("0.11")  # 330,000 / 3,000,000
    assert result.monthly_tax == D("27500")


def test_effective_rate_is_zero_for_zero_income() -> None:
    assert calculate(TaxInput(annual_income=D(0))).effective_rate == D(0)


def test_monthly_tax_rounds_half_up_to_kobo() -> None:
    # 0.15 / 12 = 0.0125 -> 0.01
    assert calculate(TaxInput(annual_income=D(800_001))).monthly_tax == D("0.01")


@pytest.mark.parametrize("income", ["0", "799999", "3000001", "26500000", "123456789.99"])
def test_band_breakdown_sums_to_total(income: str) -> None:
    result = calculate(TaxInput(annual_income=D(income)))
    assert sum(b.tax for b in result.bands) == result.total_tax
    assert sum(b.taxable_amount for b in result.bands) == result.taxable_income


def test_band_breakdown_shape() -> None:
    result = calculate(TaxInput(annual_income=D(3_000_000)))
    assert [(b.lower, b.upper) for b in result.bands] == [
        (D(0), D(800_000)),
        (D(800_000), D(3_000_000)),
        (D(3_000_000), D(12_000_000)),
        (D(12_000_000), D(25_000_000)),
        (D(25_000_000), D(50_000_000)),
        (D(50_000_000), None),
    ]
    assert [b.taxable_amount for b in result.bands] == [D(800_000), D(2_200_000), 0, 0, 0, 0]
    assert result.rules_verified is True
    assert result.tax_year == 2026
