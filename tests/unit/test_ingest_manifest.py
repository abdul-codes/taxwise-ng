from pathlib import Path

import pytest
from pydantic import ValidationError

from ingest.manifest import DEFAULT_MANIFEST, load_manifest


def test_shipped_manifest_lists_the_four_acts() -> None:
    entries = load_manifest(DEFAULT_MANIFEST)
    assert [e.short_name for e in entries] == [
        "nta-2025",
        "ntaa-2025",
        "nrsea-2025",
        "jrbea-2025",
    ]
    dates = {e.short_name: str(e.effective_date) for e in entries}
    assert dates == {
        "nta-2025": "2026-01-01",
        "ntaa-2025": "2026-01-01",
        "nrsea-2025": "2025-06-26",
        "jrbea-2025": "2025-06-26",
    }
    supplied = {e.short_name for e in entries if not e.file.startswith("TODO")}
    assert supplied == {"nta-2025", "ntaa-2025", "nrsea-2025"}
    assert all(e.has_placeholder_version == (e.short_name not in supplied) for e in entries)


def test_duplicate_short_names_are_rejected(tmp_path: Path) -> None:
    entry = "  - {file: a.pdf, act_name: A, short_name: x, year: 2025, source_version: v}\n"
    path = tmp_path / "m.yaml"
    path.write_text("documents:\n" + entry * 2)
    with pytest.raises(ValueError, match="unique"):
        load_manifest(path)


def test_unknown_fields_are_rejected(tmp_path: Path) -> None:
    path = tmp_path / "m.yaml"
    path.write_text(
        "documents:\n  - {file: a.pdf, act_name: A, short_name: x, year: 2025,"
        " source_version: v, kynd: act}\n"
    )
    with pytest.raises(ValidationError):
        load_manifest(path)
