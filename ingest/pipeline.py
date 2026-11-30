"""One document from pages to numbered chunks. No I/O beyond the PDF, no database."""

from dataclasses import dataclass, field, replace
from pathlib import Path

from ingest.arrangement import parse_arrangement, split_regions
from ingest.chunk import DEFAULT_LIMITS, Chunk, Limits, TokenCounter, chunk_unit
from ingest.clean import clean_pages, strip_repeated_lines
from ingest.extract import Page, extract_pages
from ingest.manifest import ManifestEntry
from ingest.structure import Unit, detect_structure, split_guidance


@dataclass
class DocumentResult:
    entry: ManifestEntry
    pages: int
    empty_pages: int
    expected_sections: int
    found_sections: int
    titles_matched: int
    schedules: int
    missing: list[int]
    chunks: list[Chunk]
    warnings: list[str] = field(default_factory=list)

    @property
    def has_gaps(self) -> bool:
        return bool(self.missing)

    @property
    def max_tokens(self) -> int:
        return max((chunk.token_count for chunk in self.chunks), default=0)


def process_pages(
    pages: list[Page], entry: ManifestEntry, count: TokenCounter, limits: Limits = DEFAULT_LIMITS
) -> DocumentResult:
    warnings: list[str] = []
    empty = sum(page.is_empty for page in pages)
    if entry.kind == "guidance":
        lines = clean_pages(strip_repeated_lines(pages), entry.act_name, entry.year)
        units = split_guidance(lines)
        expected = titles = 0
        found, schedules = len(units), 0
        gaps: list[int] = []
    else:
        lines = clean_pages(pages, entry.act_name, entry.year, entry.strip_patterns)
        arrangement_lines, body = split_regions(lines)
        arrangement = parse_arrangement(arrangement_lines)
        if not arrangement.titles:
            warnings.append("no Arrangement of Sections found: section titles will be empty")
        structure = detect_structure(body, arrangement.titles, arrangement.count)
        units = structure.units
        gaps = structure.missing
        expected = arrangement.count
        sections = [unit for unit in units if unit.kind == "section"]
        found, schedules = len(sections), len(units) - len(sections)
        titles = sum(unit.title is not None for unit in sections)
        if gaps:
            warnings.append(f"sections not found: {_ranges(gaps)}")
        if found + len(gaps) != expected and arrangement.titles:
            warnings.append(
                f"found {found} + missing {len(gaps)} but the Arrangement lists {expected}"
            )
    return DocumentResult(
        entry,
        len(pages),
        empty,
        expected,
        found,
        titles,
        schedules,
        gaps,
        _number(_chunks(units, entry, count, limits)),
        warnings,
    )


def process_pdf(path: Path, entry: ManifestEntry, count: TokenCounter) -> DocumentResult:
    return process_pages(extract_pages(path), entry, count)


def _chunks(
    units: list[Unit], entry: ManifestEntry, count: TokenCounter, limits: Limits
) -> list[Chunk]:
    return [
        chunk
        for unit in units
        for chunk in chunk_unit(unit, entry.act_name, entry.short_name, count, limits)
    ]


def _number(chunks: list[Chunk]) -> list[Chunk]:
    return [replace(chunk, chunk_index=index) for index, chunk in enumerate(chunks)]


def _ranges(numbers: list[int]) -> str:
    spans: list[str] = []
    start = previous = numbers[0]
    for number in [*numbers[1:], None]:
        if number is not None and number == previous + 1:
            previous = number
            continue
        spans.append(str(start) if start == previous else f"{start}-{previous}")
        if number is not None:
            start = previous = number
    return ", ".join(spans)
