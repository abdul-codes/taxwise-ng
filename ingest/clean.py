"""Page text to clean lines: running headers and footers removed, words re-joined."""

import re
from collections import Counter
from dataclasses import dataclass
from itertools import pairwise

from core.text import join_broken_word
from ingest.extract import Page

_NUMBERED = re.compile(r"^(\d{1,3})\.\s*(?:[\u2014\u2013-]|\s)")
# Kerning in the Nigeria Tax Act Gazette splits capitals: "TAXA TION", "V AT", "P ART VII".
_KERNED_CAPS = re.compile(r"(?<=[A-Z])A T(?=ION|E\b|ED\b|ES\b|ING\b|ORY\b|IVE)")
_KERNED_WORDS = [
    (re.compile(r"\bV ?A ?T\b(?<!VAT)"), "VAT"),
    (re.compile(r"\bP ART\b"), "PART"),
    (re.compile(r"\bU S\b"), "US"),
]


@dataclass(frozen=True)
class Line:
    text: str
    page: int


def header_pattern(act_name: str, year: int, extra: list[str] | None = None) -> re.Pattern[str]:
    """Whole-line pattern for a running header or footer of this Act.

    The header alternates between "A 272 2025 No . 5 <Act name>" and the reverse, and
    pypdf sometimes glues the page label to the year ("A  2612025") or splits the line.
    """
    words = re.findall(r"[A-Za-z]+", act_name)
    # Brackets in a name, as in "(Establishment)", are matched loosely like the spaces.
    name = r"[\s()]*".join(re.escape(word) for word in words)
    parts = [
        rf"{name}\s*,?",
        rf"{year}\s*No\s*\.\s*\d+",
        r"ACT\s*NO\s*\.\s*\d+",
        rf"(?-i:[A-Z])\s*\d{{2,4}}(?:{year})?",
        str(year),
        *(f"(?:{pattern})" for pattern in extra or []),
    ]
    return re.compile(rf"^(?:{'|'.join(parts)}|[,\s])+$", re.IGNORECASE)


def _full_header_search(act_name: str) -> re.Pattern[str]:
    words = re.findall(r"[A-Za-z]+", act_name)
    name = r"\s*".join(re.escape(word) for word in words)
    return re.compile(rf"{name}.*No\s*\.\s*\d+|No\s*\.\s*\d+.*{name}", re.IGNORECASE)


def _descents(lines: list[str]) -> int:
    numbers = [int(match.group(1)) for text in lines if (match := _NUMBERED.match(text))]
    return sum(later < earlier for earlier, later in pairwise(numbers))


def _fix_displaced_blocks(lines: list[str], full_header: re.Pattern[str]) -> list[str]:
    """Some pages come out of pypdf with the header in the middle and the text before it
    belonging after the text that follows. Swap the halves if that restores the numbering."""
    for index in range(3, len(lines) - 3):
        if full_header.search(lines[index]):
            swapped = [*lines[index + 1 :], *lines[:index]]
            if _descents(swapped) < _descents(lines):
                return swapped
    return lines


def rejoin_kerned_caps(text: str) -> str:
    for pattern, word in _KERNED_WORDS:
        text = pattern.sub(word, text)
    return _KERNED_CAPS.sub("AT", text)


def clean_pages(
    pages: list[Page], act_name: str, year: int, extra_patterns: list[str] | None = None
) -> list[Line]:
    header = header_pattern(act_name, year, extra_patterns)
    full_header = _full_header_search(act_name)
    lines: list[Line] = []
    for page in pages:
        raw_lines = [rejoin_kerned_caps(" ".join(raw.split())) for raw in page.text.splitlines()]
        for text in _fix_displaced_blocks([raw for raw in raw_lines if raw], full_header):
            if not header.match(text):
                lines.append(Line(text, page.number))
    return join_broken_lines(lines)


def strip_repeated_lines(pages: list[Page]) -> list[Page]:
    """For documents with no known header: drop short lines repeated on most pages."""
    if len(pages) < 4:
        return pages
    shape = re.compile(r"\d+")
    counts: Counter[str] = Counter()
    for page in pages:
        counts.update({shape.sub("#", " ".join(line.split())) for line in page.text.splitlines()})
    repeated = {key for key, seen in counts.items() if seen >= len(pages) / 2 and len(key) < 120}
    kept: list[Page] = []
    for page in pages:
        lines = [
            line
            for line in page.text.splitlines()
            if shape.sub("#", " ".join(line.split())) not in repeated
        ]
        kept.append(Page(page.number, "\n".join(lines)))
    return kept


def join_broken_lines(lines: list[Line]) -> list[Line]:
    joined: list[Line] = []
    for line in lines:
        if joined:
            merged = join_broken_word(joined[-1].text, line.text)
            if merged is not None:
                joined[-1] = Line(merged, joined[-1].page)
                continue
        joined.append(line)
    return joined
