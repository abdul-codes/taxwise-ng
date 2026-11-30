"""The Arrangement of Sections is the only place section titles appear.

Its layout varies: normally "14.Pay As You Earn", but some pages print a block of numbers and
then a block of titles, a wrapped title continues on the next line, and a number can trail
its title ("Recovery of tax67."). Heading fragments from small-caps type are skipped.
"""

import re
from dataclasses import dataclass, field

from ingest.clean import Line

_START = re.compile(r"rrangement\s+of\s+sections", re.IGNORECASE)
# The Nigeria Tax Act Gazette prints "ENECTED by the National Assembly".
_END = re.compile(r"\ben[ae]cted\b", re.IGNORECASE)
_NUMBER_FIRST = re.compile(r"^(\d{1,3})\s*\.?\s*(.*)$")
_HEADING = re.compile(r"^(?:part|chapter)\s+[ivxlc\d]+\b", re.IGNORECASE)
_NUMBER_LAST = re.compile(r"^(.*?[A-Za-z])\s*(\d{1,3})\s*\.$")
_CONNECTIVES = frozenset(
    [
        "of",
        "and",
        "for",
        "in",
        "the",
        "to",
        "by",
        "on",
        "or",
        "a",
        "an",
        "with",
        "from",
        "at",
        "under",
    ]
)


@dataclass
class Arrangement:
    titles: dict[int, str] = field(default_factory=dict)

    @property
    def count(self) -> int:
        return max(self.titles, default=0)


def split_regions(lines: list[Line]) -> tuple[list[Line], list[Line]]:
    """Return (arrangement lines, body lines). Both empty if there is no arrangement."""
    heading = next((i for i, line in enumerate(lines) if _START.search(line.text)), None)
    if heading is None:
        return [], lines
    # The heading can come after the first entries in pypdf's reading order.
    start = next(i for i, line in enumerate(lines) if line.page == lines[heading].page)
    end = next((i for i in range(heading, len(lines)) if _END.search(lines[i].text)), None)
    if end is None:
        return [], lines
    return lines[start:end], lines[end + 1 :]


def _is_noise(text: str) -> bool:
    letters = [char for char in text if char.isalpha()]
    if len(letters) < 2 and not text[:1].isdigit():
        return True
    if text[:1].isdigit():
        return False
    upper = sum(char.isupper() for char in letters)
    return upper / len(letters) > 0.8


def _continues(previous: str, text: str) -> bool:
    last_word = previous.rsplit(" ", 1)[-1].casefold()
    return text[:1].islower() or last_word in _CONNECTIVES


def _split_glued_entry(text: str, number: int) -> tuple[str, str] | None:
    """A heading and the next entry can share a line: "... Chargeable Gains33. Chargeable gains"."""
    match = re.search(rf"(?<=[A-Za-z]){number}\.\s*(?=[A-Z])", text)
    if match is None:
        return None
    return text[: match.start()], f"{number}. {text[match.end() :]}"


def parse_arrangement(lines: list[Line]) -> Arrangement:
    titles: dict[int, str] = {}
    pending: list[int] = []  # numbers waiting for a block of titles
    last: int | None = None  # the entry whose title may still be wrapping
    heading: str | None = None  # a Part or Chapter heading that may still be wrapping
    next_number = 1

    queue = [line.text for line in lines]
    while queue:
        text = queue.pop(0)
        if text == ".":
            continue
        glued = _split_glued_entry(text, next_number)
        if glued:
            queue[:0] = [glued[1]]
            text = glued[0]
        number_match = _NUMBER_FIRST.match(text)
        if number_match and int(number_match.group(1)) == next_number:
            heading = None
            rest = number_match.group(2).strip()
            if rest:
                # A full entry while numbers are still waiting: leave them untitled.
                pending = []
                titles[next_number] = rest
                last = next_number
            else:
                pending.append(next_number)
                last = None
            next_number += 1
            continue
        if _HEADING.match(text):
            heading, last = text, None
            continue
        if heading is not None and _continues(heading, text):
            heading = f"{heading} {text}"
            continue
        if _is_noise(text):
            continue
        trailing = _NUMBER_LAST.match(text)
        if trailing and int(trailing.group(2)) == next_number and not pending:
            titles[next_number] = trailing.group(1).strip()
            last = next_number
            next_number += 1
        elif last is not None and text[:1].islower():
            titles[last] = f"{titles[last]} {text}"
        elif pending:
            last = pending.pop(0)
            titles[last] = text
        elif last is not None and _continues(titles[last], text):
            titles[last] = f"{titles[last]} {text}"
    return Arrangement(titles)
