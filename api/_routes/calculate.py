from fastapi import APIRouter

from core.tax.calculator import TaxInput, TaxResult, calculate

router = APIRouter()


@router.post("/calculate")
def calculate_tax(data: TaxInput) -> TaxResult:
    """Compute personal income tax with a per-band breakdown.

    Money and rates are serialised as JSON strings (e.g. "330000.00"), never floats,
    so no precision is lost. Invalid input returns 422.
    """
    return calculate(data)
