"""Test doubles shared by unit and integration tests."""

import hashlib
import math
from collections.abc import Callable, Iterator, Sequence

from core.db.models import EMBEDDING_DIM
from core.llm.provider import LLMError
from core.retrieval.search import RetrievedChunk

Script = Sequence[str] | Callable[[str, str], Sequence[str]]


class FakeProvider:
    """Replays scripted deltas. `fail_after` raises LLMError once that many were sent."""

    def __init__(self, script: Script, fail_after: int | None = None) -> None:
        self._script = script
        self._fail_after = fail_after
        self.calls: list[tuple[str, str]] = []

    def stream(self, system: str, user: str) -> Iterator[str]:
        self.calls.append((system, user))
        deltas = self._script(system, user) if callable(self._script) else self._script
        for sent, delta in enumerate(deltas):
            if self._fail_after is not None and sent >= self._fail_after:
                raise LLMError("scripted failure")
            yield delta
        if self._fail_after is not None and self._fail_after >= len(deltas):
            raise LLMError("scripted failure")


def fake_embed(text: str) -> list[float]:
    """Deterministic bag-of-words vector: texts sharing words are close in cosine distance."""
    vector = [0.0] * EMBEDDING_DIM
    for word in text.casefold().split():
        digest = hashlib.sha256(word.strip(".,?;:()\"'").encode()).digest()
        vector[int.from_bytes(digest[:4], "big") % EMBEDDING_DIM] += 1.0
    norm = math.sqrt(sum(v * v for v in vector)) or 1.0
    return [v / norm for v in vector]


def make_chunk(
    chunk_id: int = 1,
    *,
    short_name: str = "tst-2025",
    act_name: str = "Test Tax Act 2025",
    section_number: str = "14",
    section_title: str | None = "Employer returns",
    body: str = "An employer shall file monthly returns of tax deducted from employees.",
) -> RetrievedChunk:
    label = f"Section {section_number}" if section_number[:1].isdigit() else section_number
    header = f"{act_name}, {label}" + (f": {section_title}" if section_title else "")
    key_part = f"s{section_number}" if section_number[:1].isdigit() else "sch4"
    return RetrievedChunk(
        id=chunk_id,
        short_name=short_name,
        act_name=act_name,
        section_key=f"{short_name}-{key_part}",
        section_number=section_number,
        section_title=section_title,
        content=f"{header}\n{body}",
    )
