"""Tax rules: loaded once from YAML and validated."""

from decimal import Decimal
from functools import lru_cache
from pathlib import Path
from typing import Annotated, Self

import yaml
from pydantic import BaseModel, ConfigDict, Field, model_validator

# Resolved from this file, not the working directory, which differs when deployed.
DEFAULT_RULES_PATH = Path(__file__).resolve().parents[2] / "tax_rules" / "2026.yaml"

Rate = Annotated[Decimal, Field(ge=0, le=1, allow_inf_nan=False)]


class BandRule(BaseModel):
    model_config = ConfigDict(frozen=True)

    # None marks the unbounded top band.
    width: Annotated[Decimal, Field(gt=0, allow_inf_nan=False)] | None
    rate: Rate


class RentRelief(BaseModel):
    model_config = ConfigDict(frozen=True)

    rate: Rate
    cap: Annotated[Decimal, Field(ge=0, allow_inf_nan=False)]


class TaxRules(BaseModel):
    model_config = ConfigDict(frozen=True)

    verified: bool
    tax_year: int
    bands: tuple[BandRule, ...]
    rent_relief: RentRelief

    @model_validator(mode="after")
    def _check_bands(self) -> Self:
        unbounded = [i for i, band in enumerate(self.bands) if band.width is None]
        if unbounded != [len(self.bands) - 1]:
            raise ValueError("exactly one band must be unbounded, and it must be the last")
        return self


def load_rules_from(path: Path) -> TaxRules:
    with path.open(encoding="utf-8") as f:
        return TaxRules.model_validate(yaml.safe_load(f))


@lru_cache
def get_rules() -> TaxRules:
    return load_rules_from(DEFAULT_RULES_PATH)
