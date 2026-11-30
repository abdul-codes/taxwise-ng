"""manifest.yaml: the metadata that can't be read from a PDF's filename."""

from datetime import date
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict

DEFAULT_MANIFEST = Path(__file__).resolve().parent / "manifest.yaml"
PLACEHOLDER_PREFIX = "TODO"


class ManifestEntry(BaseModel):
    model_config = ConfigDict(extra="forbid")

    file: str
    act_name: str
    short_name: str
    year: int
    effective_date: date | None = None
    source_version: str
    kind: Literal["act", "guidance"] = "act"
    # Extra whole-line regexes to drop as running headers or footers, for odd copies.
    strip_patterns: list[str] = []

    @property
    def has_placeholder_version(self) -> bool:
        return self.source_version.startswith(PLACEHOLDER_PREFIX)


def load_manifest(path: Path = DEFAULT_MANIFEST) -> list[ManifestEntry]:
    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    entries = [ManifestEntry.model_validate(item) for item in raw.get("documents", [])]
    names = [entry.short_name for entry in entries]
    if len(set(names)) != len(names):
        raise ValueError("manifest: short_name values must be unique")
    return entries
