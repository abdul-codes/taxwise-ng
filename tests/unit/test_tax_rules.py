from decimal import Decimal
from pathlib import Path

import pytest
from pydantic import ValidationError

from core.tax.rules import DEFAULT_RULES_PATH, get_rules, load_rules_from

VALID = """
verified: true
tax_year: 2030
bands:
  - { width: 100, rate: "0.10" }
  - { width: null, rate: "0.20" }
rent_relief: { rate: "0.20", cap: 500 }
"""


def write(tmp_path: Path, text: str) -> Path:
    path = tmp_path / "rules.yaml"
    path.write_text(text)
    return path


def test_real_rules_load_and_are_verified() -> None:
    assert DEFAULT_RULES_PATH.is_file()
    rules = get_rules()
    assert rules is get_rules()  # cached
    assert rules.verified is True
    assert [b.rate for b in rules.bands][:2] == [Decimal("0.00"), Decimal("0.15")]


def test_valid_rules_load(tmp_path: Path) -> None:
    rules = load_rules_from(write(tmp_path, VALID))
    assert rules.tax_year == 2030
    assert rules.bands[-1].width is None


@pytest.mark.parametrize(
    "bad_bands",
    [
        # unbounded band is not last
        '[{ width: null, rate: "0.1" }, { width: 100, rate: "0.2" }]',
        # no unbounded band
        '[{ width: 100, rate: "0.1" }, { width: 100, rate: "0.2" }]',
        # two unbounded bands
        '[{ width: null, rate: "0.1" }, { width: null, rate: "0.2" }]',
        # rate above 1
        '[{ width: 100, rate: "1.5" }, { width: null, rate: "0.2" }]',
        # negative rate
        '[{ width: 100, rate: "-0.1" }, { width: null, rate: "0.2" }]',
        # non-positive width
        '[{ width: 0, rate: "0.1" }, { width: null, rate: "0.2" }]',
        # empty
        "[]",
    ],
)
def test_bad_bands_are_rejected(tmp_path: Path, bad_bands: str) -> None:
    text = VALID.replace(
        VALID[VALID.index("bands:") : VALID.index("rent_relief")], f"bands: {bad_bands}\n"
    )
    with pytest.raises(ValidationError):
        load_rules_from(write(tmp_path, text))


def test_bad_rent_relief_rate_is_rejected(tmp_path: Path) -> None:
    text = VALID.replace('rate: "0.20", cap', 'rate: "2", cap')
    with pytest.raises(ValidationError):
        load_rules_from(write(tmp_path, text))
