"""Personal income tax computation. Pure: no I/O. Decimal throughout, rounded only at output."""

from decimal import ROUND_HALF_UP, Decimal
from enum import StrEnum
from typing import Annotated, Self

from pydantic import BaseModel, Field, model_validator

from core.tax.rules import TaxRules, get_rules

KOBO = Decimal("0.01")
RATIO_PLACES = Decimal("0.000001")
MONTHS = Decimal(12)

# 18 digits at 2 places covers any realistic income and bounds the arithmetic.
Money = Annotated[Decimal, Field(ge=0, max_digits=18, decimal_places=2, allow_inf_nan=False)]


class Currency(StrEnum):
    NGN = "NGN"
    USD = "USD"


class TaxInput(BaseModel):
    """All money fields are in `currency`; USD amounts are converted at `usd_rate`."""

    annual_income: Money
    currency: Currency = Currency.NGN
    usd_rate: Annotated[
        Decimal | None, Field(gt=0, max_digits=12, decimal_places=6, allow_inf_nan=False)
    ] = None
    pension: Money = Decimal(0)
    nhf: Money = Decimal(0)
    nhis: Money = Decimal(0)
    annual_rent: Money = Decimal(0)
    other_deductions: Money = Decimal(0)

    @model_validator(mode="after")
    def _check_rate(self) -> Self:
        if self.currency is Currency.USD and self.usd_rate is None:
            raise ValueError("usd_rate is required when currency is USD")
        if self.currency is Currency.NGN and self.usd_rate is not None:
            raise ValueError("usd_rate is only allowed when currency is USD")
        return self


class BandResult(BaseModel):
    lower: Decimal
    upper: Decimal | None
    rate: Decimal
    taxable_amount: Decimal
    tax: Decimal


class TaxResult(BaseModel):
    gross_income_ngn: Decimal
    rent_relief: Decimal
    total_deductions: Decimal
    taxable_income: Decimal
    bands: list[BandResult]
    total_tax: Decimal
    effective_rate: Decimal
    monthly_tax: Decimal
    rules_verified: bool
    tax_year: int


def _round(value: Decimal, places: Decimal = KOBO) -> Decimal:
    return value.quantize(places, rounding=ROUND_HALF_UP)


def calculate(data: TaxInput, rules: TaxRules | None = None) -> TaxResult:
    rules = rules or get_rules()
    factor = data.usd_rate if data.currency is Currency.USD and data.usd_rate else Decimal(1)

    gross = data.annual_income * factor
    rent_relief = min(data.annual_rent * factor * rules.rent_relief.rate, rules.rent_relief.cap)
    deductions = (data.pension + data.nhf + data.nhis + data.other_deductions) * factor
    total_deductions = deductions + rent_relief
    taxable = max(Decimal(0), gross - total_deductions)

    bands: list[BandResult] = []
    lower = Decimal(0)
    remaining = taxable
    for band in rules.bands:
        amount = remaining if band.width is None else min(remaining, band.width)
        upper = None if band.width is None else lower + band.width
        # Rounded per band so the breakdown always sums to the total.
        bands.append(
            BandResult(
                lower=_round(lower),
                upper=None if upper is None else _round(upper),
                rate=band.rate,
                taxable_amount=_round(amount),
                tax=_round(amount * band.rate),
            )
        )
        remaining -= amount
        if upper is not None:
            lower = upper

    total_tax = sum((b.tax for b in bands), Decimal(0))
    effective = total_tax / gross if gross else Decimal(0)
    return TaxResult(
        gross_income_ngn=_round(gross),
        rent_relief=_round(rent_relief),
        total_deductions=_round(total_deductions),
        taxable_income=_round(taxable),
        bands=bands,
        total_tax=total_tax,
        effective_rate=_round(effective, RATIO_PLACES),
        monthly_tax=_round(total_tax / MONTHS),
        rules_verified=rules.verified,
        tax_year=rules.tax_year,
    )
