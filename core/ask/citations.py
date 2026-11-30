"""Keep only citations that can be proven from the chunks that were actually retrieved.

A citation survives when its act resolves to a retrieved document, its section resolves to
a retrieved section of that document, its quote has at least MIN_QUOTE_WORDS words (or
MIN_FIGURE_QUOTE_WORDS when it holds a figure, as in "Next N2,200,000 at 15%"), and the
normalised quote appears in the body of a retrieved chunk of that section.
"""

import re
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from typing import Any

from core.retrieval.search import RetrievedChunk
from core.text import normalise, strip_header

MIN_QUOTE_WORDS = 5
MIN_FIGURE_QUOTE_WORDS = 3
LEVELS = ("low", "medium", "high")

# Schedules are stored as "Fourth Schedule"; models also write "Schedule 4".
_ORDINALS = [
    "first",
    "second",
    "third",
    "fourth",
    "fifth",
    "sixth",
    "seventh",
    "eighth",
    "ninth",
    "tenth",
    "eleventh",
    "twelfth",
    "thirteenth",
    "fourteenth",
    "fifteenth",
]
_ORDINAL_SCHEDULE = re.compile(rf"\b({'|'.join(_ORDINALS)})\s+schedule\b")
_NUMBERED_SCHEDULE = re.compile(r"\bschedule\s+(\d{1,2})\b")
_SECTION_NUMBER = re.compile(r"^(?:sections?|sec\.?|s\.?)?\s*(\d+[a-z]?)(?![a-z0-9])")


@dataclass(frozen=True)
class Citation:
    act: str
    section: str
    quote: str
    section_key: str


def _alias(name: str) -> str:
    collapsed = re.sub(r"[^a-z0-9]+", " ", normalise(name)).strip()
    return collapsed.removeprefix("the ")


def normalise_section(raw: str) -> str:
    """ "Section 30(2)(a)" -> "30"; "the Fourth Schedule, Part II" -> "fourth schedule"."""
    text = normalise(raw)
    ordinal = _ORDINAL_SCHEDULE.search(text)
    if ordinal:
        return f"{ordinal.group(1)} schedule"
    numbered = _NUMBERED_SCHEDULE.search(text)
    if numbered and 1 <= int(numbered.group(1)) <= len(_ORDINALS):
        return f"{_ORDINALS[int(numbered.group(1)) - 1]} schedule"
    number = _SECTION_NUMBER.match(text)
    return number.group(1) if number else text


def _body(chunk: RetrievedChunk) -> str:
    # The header line only repeats the act and section, so it is no evidence for a quote.
    return normalise(strip_header(chunk.content))


def _long_enough(quote: str) -> bool:
    """Short quotes match too easily, unless a figure makes them specific."""
    words = len(quote.split())
    has_figure = any(char.isdigit() for char in quote)
    return words >= (MIN_FIGURE_QUOTE_WORDS if has_figure else MIN_QUOTE_WORDS)


def _resolve(
    act: str, section: str, quote: str, chunks: Sequence[RetrievedChunk]
) -> RetrievedChunk | None:
    if not _long_enough(quote):
        return None
    wanted_act = _alias(act)
    wanted_section = normalise_section(section)
    wanted_quote = normalise(quote)
    for chunk in chunks:
        if wanted_act not in (_alias(chunk.act_name), _alias(chunk.short_name)):
            continue
        if normalise_section(chunk.section_number) != wanted_section:
            continue
        if wanted_quote in _body(chunk):
            return chunk
    return None


def _one_level_lower(confidence: str) -> str:
    return LEVELS[max(LEVELS.index(confidence) - 1, 0)]


def _as_citation(raw: object, chunks: Sequence[RetrievedChunk]) -> Citation | None:
    if not isinstance(raw, dict):
        return None
    act, section, quote = raw.get("act"), raw.get("section"), raw.get("quote")
    if not (isinstance(act, str) and isinstance(quote, str)):
        return None
    if isinstance(section, int):
        section = str(section)
    if not isinstance(section, str):
        return None
    chunk = _resolve(act, section, quote, chunks)
    if chunk is None:
        return None
    return Citation(chunk.act_name, chunk.section_number, quote.strip(), chunk.section_key)


def validate_citations(
    raw: Sequence[Any], stated_confidence: str, chunks: Sequence[RetrievedChunk]
) -> tuple[list[Citation], str]:
    """Surviving citations and the adjusted confidence."""
    confidence = stated_confidence if stated_confidence in LEVELS else "low"
    valid: list[Citation] = []
    seen: set[tuple[str, str]] = set()
    dropped = 0
    for item in raw:
        citation = _as_citation(item, chunks)
        if citation is None:
            dropped += 1
            continue
        identity = (citation.section_key, normalise(citation.quote))
        if identity not in seen:  # the same quote twice is one citation, not a failure
            seen.add(identity)
            valid.append(citation)
    if not valid:
        return [], "low"
    if dropped:
        confidence = _one_level_lower(confidence)
    return valid, confidence


def citation_dicts(citations: Sequence[Citation]) -> list[dict[str, str]]:
    return [asdict(citation) for citation in citations]
