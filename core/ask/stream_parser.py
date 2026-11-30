"""Split a model stream into answer text and the JSON tail after the sentinel.

Text is released as soon as it cannot be part of the sentinel. Trailing whitespace is held
too, so the newline before the sentinel never reaches the reader.
"""

import json
from dataclasses import dataclass
from typing import Any

from core.llm.prompt import SENTINEL

_FENCE = "```"


@dataclass(frozen=True)
class Tail:
    """The model's JSON, loosely typed: citations.validate_citations checks every field."""

    citations: list[Any]
    confidence: str


EMPTY_TAIL = Tail(citations=[], confidence="low")


def _partial_sentinel_length(text: str) -> int:
    """Length of the longest suffix of `text` that is a proper prefix of the sentinel."""
    for size in range(min(len(text), len(SENTINEL) - 1), 0, -1):
        if SENTINEL.startswith(text[-size:]):
            return size
    return 0


def parse_tail(raw: str) -> Tail:
    body = raw.strip()
    if body.startswith(_FENCE):
        body = body.removeprefix(_FENCE).removeprefix("json").removesuffix(_FENCE).strip()
    try:
        data = json.loads(body)
    except ValueError:
        return EMPTY_TAIL
    if not isinstance(data, dict) or not isinstance(data.get("citations"), list):
        return EMPTY_TAIL
    confidence = data.get("confidence")
    return Tail(data["citations"], confidence if isinstance(confidence, str) else "low")


class StreamParser:
    def __init__(self) -> None:
        self._held = ""
        self._tail: list[str] = []
        self._in_tail = False
        self._started = False

    def feed(self, delta: str) -> str:
        """Answer text that is now safe to show."""
        if self._in_tail:
            self._tail.append(delta)
            return ""
        self._held += delta
        found = self._held.find(SENTINEL)
        if found >= 0:
            self._in_tail = True
            self._tail.append(self._held[found + len(SENTINEL) :])
            ready, self._held = self._held[:found].rstrip(), ""
            return self._release(ready)
        safe = self._held[: len(self._held) - _partial_sentinel_length(self._held)]
        cut = len(safe.rstrip())
        ready, self._held = self._held[:cut], self._held[cut:]
        return self._release(ready)

    def finish(self) -> tuple[str, Tail]:
        """Text still held back, and the parsed tail (empty when there was no sentinel)."""
        if self._in_tail:
            return "", parse_tail("".join(self._tail))
        rest, self._held = self._release(self._held.rstrip()), ""
        return rest, EMPTY_TAIL

    def _release(self, text: str) -> str:
        if not self._started:
            text = text.lstrip()
            self._started = bool(text)
        return text
