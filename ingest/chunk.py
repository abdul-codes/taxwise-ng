"""Token-bounded chunks. A chunk never spans two units, and each starts with a header line.

A unit that is too long splits at subsections "(1)", then paragraphs "(a)", then other
blocks, then sentences, then words. Adjacent pieces are packed back up to the limit.
"""

import re
from collections.abc import Callable
from dataclasses import dataclass

from core.text import clean_for_storage
from ingest.clean import Line
from ingest.structure import Unit

TokenCounter = Callable[[str], int]

_SUBSECTION = re.compile(r"^\(\s*\d+[A-Za-z]?\s*\)|^\d+\.\s")
_PARAGRAPH = re.compile(r"^\(\s*[a-z]{1,4}\s*\)")
_OTHER_BLOCK = re.compile(r"^[\"“]|^Provided\b")
_REFERENCE_END = re.compile(
    r"\b(sections?|subsections?|paragraphs?|regulations?|schedules?|rules?)$", re.IGNORECASE
)
_SENTENCE_BREAK = re.compile(r"(?<=[.;:])\s+(?=[A-Z\"(“])")
_PARAGRAPH_END = re.compile(r"[.!?:;]$")
_PARAGRAPH_START = re.compile(r"^[A-Z0-9•\-(]")


@dataclass(frozen=True)
class Limits:
    max_tokens: int = 480  # packing target ceiling, header included
    hard_cap: int = 500  # the model truncates at 512
    min_tokens: int = 200


@dataclass(frozen=True)
class Block:
    text: str
    level: int  # 1 subsection, 2 paragraph, 3 other block, 0 continuation
    page_start: int
    page_end: int


@dataclass(frozen=True)
class Piece:
    text: str
    page_start: int
    page_end: int
    continues: bool = False  # starts mid-paragraph (a later sentence of the same block)


@dataclass(frozen=True)
class Chunk:
    chunk_index: int
    section_key: str
    section_number: str
    section_title: str | None
    part: str | None
    chapter: str | None
    page_start: int
    page_end: int
    content: str
    token_count: int


def build_header(act_name: str, unit: Unit) -> str:
    label = unit.number if unit.kind != "section" else f"Section {unit.number}"
    header = f"{act_name}, {label}"
    return f"{header}: {unit.title}" if unit.title else header


def _level(text: str, kind: str) -> int:
    if _SUBSECTION.match(text):
        return 1
    if _PARAGRAPH.match(text):
        return 2
    if kind == "schedule" or _OTHER_BLOCK.match(text):
        return 3
    return 0


def make_blocks(lines: list[Line], kind: str) -> list[Block]:
    """Group lines into blocks. Sections and guidance are re-flowed into paragraphs;
    schedules keep one block per line so tables stay readable."""
    blocks: list[Block] = []
    for line in lines:
        text = clean_for_storage(line.text)
        if not text:
            continue
        level = _level(text, kind)
        if blocks and not _starts_block(blocks[-1], text, level, kind):
            last = blocks[-1]
            blocks[-1] = Block(f"{last.text} {text}", last.level, last.page_start, line.page)
        else:
            blocks.append(Block(text, level or 3, line.page, line.page))
    return blocks


def _starts_block(previous: Block, text: str, level: int, kind: str) -> bool:
    if kind == "schedule":
        return True
    if kind == "guidance":
        return bool(_PARAGRAPH_END.search(previous.text) and _PARAGRAPH_START.match(text))
    return level > 0 and not _REFERENCE_END.search(previous.text)


class _Splitter:
    def __init__(self, header: str, count: TokenCounter, limits: Limits) -> None:
        self.header = header
        self.count = count
        self.limits = limits

    def fits(self, text: str) -> bool:
        return self.count(f"{self.header}\n{text}") <= self.limits.max_tokens

    def split(self, blocks: list[Block], level: int = 1) -> list[Piece]:
        text = "\n".join(block.text for block in blocks)
        pages = (min(b.page_start for b in blocks), max(b.page_end for b in blocks))
        if self.fits(text):
            return [Piece(text, *pages)]
        if level <= 2:
            groups = _group(blocks, level)
            if len(groups) == 1:
                return self.split(blocks, level + 1)
            return self.pack([p for group in groups for p in self.split(group, level + 1)])
        if len(blocks) > 1:
            return self.pack([p for block in blocks for p in self.split([block], level)])
        return self.split_sentences(blocks[0])

    def split_sentences(self, block: Block) -> list[Piece]:
        sentences = _SENTENCE_BREAK.split(block.text)
        pieces: list[Piece] = []
        for number, sentence in enumerate(sentences):
            for offset, part in enumerate(self.split_words(sentence)):
                continues = number > 0 or offset > 0
                pieces.append(Piece(part, block.page_start, block.page_end, continues))
        return self.pack(pieces)

    def split_words(self, text: str) -> list[str]:
        if self.fits(text):
            return [text]
        parts: list[str] = []
        current = ""
        for word in text.split():
            candidate = f"{current} {word}".strip()
            if self.fits(candidate):
                current = candidate
                continue
            if current:
                parts.append(current)
            current = word
            while not self.fits(current):  # a single unbreakable token
                half = len(current) // 2
                parts.append(current[:half])
                current = current[half:]
        return [*parts, current] if current else parts

    def pack(self, pieces: list[Piece]) -> list[Piece]:
        packed: list[Piece] = []
        for piece in pieces:
            if packed:
                merged = _join(packed[-1], piece)
                if self.fits(merged.text):
                    packed[-1] = merged
                    continue
            packed.append(piece)
        return packed


def _group(blocks: list[Block], level: int) -> list[list[Block]]:
    groups: list[list[Block]] = []
    for block in blocks:
        if groups and 0 < block.level <= level:
            groups.append([block])
        elif groups:
            groups[-1].append(block)
        else:
            groups.append([block])
    return groups


def _join(first: Piece, second: Piece) -> Piece:
    separator = " " if second.continues else "\n"
    return Piece(
        f"{first.text}{separator}{second.text}",
        min(first.page_start, second.page_start),
        max(first.page_end, second.page_end),
        first.continues,
    )


DEFAULT_LIMITS = Limits()


def chunk_unit(
    unit: Unit,
    act_name: str,
    short_name: str,
    count: TokenCounter,
    limits: Limits = DEFAULT_LIMITS,
) -> list[Chunk]:
    """Chunks for one unit; chunk_index is left at 0 for the caller to number."""
    blocks = make_blocks(unit.lines, unit.kind)
    if not blocks:
        return []
    header = build_header(act_name, unit)
    pieces = _Splitter(header, count, limits).split(blocks)
    key = f"{short_name}-{unit.key}"
    chunks: list[Chunk] = []
    for piece in pieces:
        content = f"{header}\n{piece.text}"
        tokens = count(content)
        if tokens > limits.hard_cap:
            raise ValueError(f"{key}: chunk of {tokens} tokens exceeds {limits.hard_cap}")
        chunks.append(
            Chunk(
                0,
                key,
                unit.number,
                unit.title,
                unit.part,
                unit.chapter,
                piece.page_start,
                piece.page_end,
                content,
                tokens,
            )
        )
    return chunks
