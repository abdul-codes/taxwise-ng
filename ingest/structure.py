"""Walk the body and track Chapter, Part, Section and Schedule.

A section start is accepted only when it carries the next expected number, which rejects
numbered lists inside sections. If the expected number never appears, it is first retried
with a looser test (lowercase text after the number) and then reported as a gap.
"""

import re
from dataclasses import dataclass, field, replace
from typing import Literal

from ingest.clean import Line

ORDINALS = [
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

# "14.—(1) ...", "15. . Notwithstanding", "10.Suspension", "1. The objective",
# and "`109. (1)" with a stray backtick in the Nigeria Tax Act Gazette.
_SECTION_START = re.compile(r"^`?(\d{1,3})\s*\.\s*(?:\.\s*)?(?:[\u2014\u2013-]+\s*)?(.*)$")
_CHAPTER = re.compile(r"^CHAPTER\s+([A-Z]+|\d+)\b\s*(?:[\u2014\u2013:-]+\s*(.*))?$")
_PART = re.compile(r"^PART\s+([A-Z]+|\d+)\b\s*(?:[\u2014\u2013:-]+\s*(.*))?$")
_SCHEDULES_HEADING = re.compile(r"^SCHEDULES?$")
_SCHEDULE_HEADING = re.compile(
    rf"^({'|'.join(ORDINALS)})\s+schedule\b[\s:\u2014\u2013-]*(.*)$", re.IGNORECASE
)
# The Gazette's bill-passage certificate follows the last schedule.
_TERMINATOR = re.compile(r"^SCHEDULE TO THE .*\bBILL\b")
_MARGINAL_SPAN = 6
_MARGINAL_MAX_CHARS = 70
_TITLE_WINDOW = 3
# A schedule can list the sections that refer to it before its title, over several lines:
# "Sections 18(4)(b), 27(1), (2)," ... "190(1)(a)(iv), (b)(ii) and (c)(i)". These don't count
# against the title window.
_REFERENCE_LINE = re.compile(
    r"^(?:sections?\s+)?(?:\d+|\([a-z\d]{1,4}\)|and\b|[,\s])+$", re.IGNORECASE
)


@dataclass
class Unit:
    kind: Literal["section", "schedule", "guidance"]
    number: str  # "30", "Fourth Schedule", or a guidance heading
    key: str  # "s30", "sch4", "h3"
    title: str | None
    chapter: str | None
    part: str | None
    lines: list[Line] = field(default_factory=list)


@dataclass
class Structure:
    units: list[Unit]
    missing: list[int]  # section numbers never found


def _letters_upper_ratio(text: str) -> float:
    letters = [char for char in text if char.isalpha()]
    return sum(char.isupper() for char in letters) / len(letters) if letters else 0.0


def is_title_line(text: str) -> bool:
    """An all-caps line of at least three letters, such as a heading's title."""
    return sum(char.isalpha() for char in text) >= 3 and _letters_upper_ratio(text) > 0.8


def _alnum(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", text.casefold())


def strip_marginal_notes(lines: list[Line], titles: dict[int, str]) -> list[Line]:
    """Drop marginal notes, which pypdf scatters through the body as short title lines."""
    known = {_alnum(title) for title in titles.values()}
    if not known:
        return lines
    kept: list[Line] = []
    i = 0
    while i < len(lines):
        span = _marginal_span(lines, i, known)
        if span:
            i += span
        else:
            kept.append(_strip_trailing_title(lines[i], titles))
            i += 1
    return kept


def _strip_trailing_title(line: Line, titles: dict[int, str]) -> Line:
    """A marginal note can also land at the end of a line: "... as the Act, 2025. Citation"."""
    for title in titles.values():
        head = line.text[: -len(title)].rstrip() if line.text.endswith(title) else ""
        if len(title) >= 8 and head.endswith((".", ";", ":")):
            return Line(head, line.page)
    return line


def _marginal_span(lines: list[Line], start: int, known: set[str]) -> int:
    joined = ""
    best = 0
    for length in range(1, _MARGINAL_SPAN + 1):
        if start + length > len(lines):
            break
        text = lines[start + length - 1].text
        if len(text) > _MARGINAL_MAX_CHARS or text[0].isdigit() or text[0] == "(":
            break
        if text.endswith((".", ";", ":")):
            break
        joined += _alnum(text)
        if joined in known:
            best = length
    return best


def _truncate_at_terminator(lines: list[Line]) -> list[Line]:
    for line in lines:
        if _TERMINATOR.match(line.text):
            return [kept for kept in lines if kept.page < line.page]
    return lines


def _heading_label(match: re.Match[str], word: str, following: str | None) -> str:
    title = match.group(2) or following
    label = f"{word} {match.group(1)}"
    return f"{label} \u2014 {title.strip()}" if title else label


def _schedule_match(text: str, ordinal_index: int) -> re.Match[str] | None:
    match = _SCHEDULE_HEADING.match(text)
    if (
        match is None
        or ordinal_index >= len(ORDINALS)
        or match.group(1).casefold() != ORDINALS[ordinal_index]
    ):
        return None
    rest = match.group(2).strip()
    return match if not rest or is_title_line(rest) else None


def _section_rest(text: str, expected: int, relaxed: bool) -> str | None:
    match = _SECTION_START.match(text)
    if match is None or int(match.group(1)) != expected:
        return None
    rest = match.group(2).strip()
    if rest and not relaxed and not (rest[0].isupper() or rest[0] in "(\"'\u201c\u2018"):
        return None
    return rest


class _Scan:
    def __init__(self, total: int, relaxed: set[int], missing: set[int]) -> None:
        self.total = total
        self.relaxed = relaxed
        self.missing = missing
        self.expected = 1
        self.units: list[Unit] = []
        self.chapter: str | None = None
        self.part: str | None = None
        self.in_schedules = False
        self.saw_schedules_heading = False
        self.queued: Line | None = None  # text split off a line, to be processed next
        self.title_window = 0  # lines after a schedule heading that may hold its title

    @property
    def current(self) -> Unit | None:
        return self.units[-1] if self.units else None

    def _sections_done(self) -> bool:
        return self.total > 0 and self.expected > self.total

    def _inline_after(self, unit: Unit, page: int, rest: str) -> int:
        """The line that opened a section may also hold the start of the next one."""
        split = self._split_inline_start(Line(rest, page))
        if split:
            unit.lines[-1] = split[0]
            self.queued = split[1]
        return 1

    def _split_inline_start(self, line: Line) -> list[Line] | None:
        """A section can start mid-line: after a sentence end, or after an all-caps heading."""
        if self.expected in self.missing:
            return None
        pattern = (
            rf"(?:(?<=[.;:])|(?<=[A-Z]))\s+(?={self.expected}\.\s*(?:[\u2014\u2013-]+\s*)?[A-Z(])"
        )
        match = re.search(pattern, line.text)
        if match is None or match.start() == 0:
            return None
        before, after = line.text[: match.start()], line.text[match.end() :]
        return [Line(before, line.page), Line(after, line.page)]

    def run(self, lines: list[Line]) -> None:
        lines = list(lines)
        i = 0
        while i < len(lines):
            line = lines[i]
            if not self.in_schedules:
                split = self._split_inline_start(line)
                if split:
                    lines[i : i + 1] = split
                    continue
            following = lines[i + 1].text if i + 1 < len(lines) else None
            step = 1
            if not self.in_schedules:
                step = self._section_step(line, following)
            else:
                match = _schedule_match(line.text, self.schedule_count)
                if match:
                    step = self._start_schedule(match, self.schedule_count, following)
                elif self.current:
                    self._schedule_line(self.current, line)
            i += step
            if self.queued:
                lines.insert(i, self.queued)
                self.queued = None
        while self.expected in self.missing:
            self.expected += 1

    def _schedule_line(self, unit: Unit, line: Line) -> None:
        if self.title_window:
            if not _REFERENCE_LINE.match(line.text):
                self.title_window -= 1
            if is_title_line(line.text):
                unit.title = line.text.capitalize()
                self.title_window = 0
                return
        unit.lines.append(line)

    @property
    def schedule_count(self) -> int:
        return sum(unit.kind == "schedule" for unit in self.units)

    def _start_schedule(self, match: re.Match[str], index: int, following: str | None) -> int:
        title = match.group(2).strip()
        consumed = 1
        if not title and following is not None and is_title_line(following):
            title, consumed = following, 2
        label = f"{ORDINALS[index].capitalize()} Schedule"
        self.units.append(
            Unit("schedule", label, f"sch{index + 1}", title.capitalize() or None, None, None)
        )
        self.in_schedules = True
        self.title_window = 0 if title else _TITLE_WINDOW
        return consumed

    def _section_step(self, line: Line, following: str | None) -> int:
        text = line.text
        while self.expected in self.missing:
            self.expected += 1
        if _SCHEDULES_HEADING.match(text):
            self.saw_schedules_heading = True
            return 1
        for pattern, word in ((_CHAPTER, "CHAPTER"), (_PART, "PART")):
            heading = pattern.match(text)
            if heading:
                extra = following if not heading.group(2) and following else None
                extra_used = bool(extra and is_title_line(extra) and not self._is_heading(extra))
                label = _heading_label(heading, word, extra if extra_used else None)
                if word == "CHAPTER":
                    self.chapter, self.part = label, None
                else:
                    self.part = label
                return 2 if extra_used else 1
        rest = _section_rest(text, self.expected, self.expected in self.relaxed)
        if rest is not None:
            unit = Unit("section", str(self.expected), f"s{self.expected}", None, None, None)
            unit.chapter, unit.part = self.chapter, self.part
            if rest:
                unit.lines.append(Line(rest, line.page))
            self.units.append(unit)
            self.expected += 1
            return 1 if not rest else self._inline_after(unit, line.page, rest)
        if self._sections_done() or self.saw_schedules_heading:
            match = _schedule_match(text, 0)
            if match:
                return self._start_schedule(match, 0, following)
        if self.current:
            self.current.lines.append(line)
        return 1

    @staticmethod
    def _is_heading(text: str) -> bool:
        return bool(_CHAPTER.match(text) or _PART.match(text) or _SCHEDULES_HEADING.match(text))


def detect_structure(body: list[Line], titles: dict[int, str], total: int) -> Structure:
    """Split the body into section and schedule units. total=0 means no arrangement was found."""
    body = _truncate_at_terminator(strip_marginal_notes(body, titles))
    relaxed: set[int] = set()
    missing: set[int] = set()
    while True:
        scan = _Scan(total, relaxed, missing)
        scan.run(body)
        stuck = scan.expected
        if total == 0 or stuck > total:
            break
        if stuck not in relaxed:
            relaxed.add(stuck)
        elif stuck not in missing:
            missing.add(stuck)
        else:
            break
    units = [
        replace(unit, title=titles.get(int(unit.number))) if unit.kind == "section" else unit
        for unit in scan.units
    ]
    return Structure(units, sorted(missing))


_NUMBERED_HEADING = re.compile(r"^(?:\d+(?:\.\d+)*\.?|[A-Z]\.|(?:Part|Section|Chapter)\s+\w+)\s+\S")


def _is_guidance_heading(text: str) -> bool:
    if len(text) > 100 or text.endswith((".", ",", ";", ":")):
        return False
    return is_title_line(text) or bool(_NUMBERED_HEADING.match(text) and len(text) <= 80)


def split_guidance(lines: list[Line]) -> list[Unit]:
    """Guidance notes have no section numbers: every heading line starts a unit."""
    units: list[Unit] = []
    for line in lines:
        if _is_guidance_heading(line.text):
            units.append(Unit("guidance", line.text, f"h{len(units) + 1}", None, None, None))
        else:
            if not units:
                units.append(Unit("guidance", "Introduction", "h1", None, None, None))
            units[-1].lines.append(line)
    return [unit for unit in units if unit.lines]
