"""Text helpers shared by ingest and citation validation.

normalise() is for comparing text (quotes, search keys); clean_for_storage() is for what
goes in the database, so it keeps case.
"""

# ruff: noqa: RUF001
# The lookalike quotes and dashes below are the point of this file.

import re
import unicodedata

_PUNCTUATION_MAP = str.maketrans(
    {
        "‘": "'",
        "’": "'",
        "‚": "'",
        "‛": "'",
        "′": "'",
        "“": '"',
        "”": '"',
        "„": '"',
        "‟": '"',
        "″": '"',
        "‐": "-",
        "‑": "-",
        "‒": "-",
        "–": "-",
        "—": "-",
        "―": "-",
        "−": "-",
        "­": None,  # soft hyphen
        "​": None,  # zero-width space
        "﻿": None,
    }
)

# A line-break hyphen after one of these is part of the word, so it is kept ("mid-stream").
_COMPOUND_PREFIXES = frozenset(
    {"mid", "non", "self", "semi", "anti", "ex", "co", "vice", "cross", "inter", "multi", "sub"}
)

_BROKEN_WORD = re.compile(r"([A-Za-z]+)-[ \t]*\n[ \t]*([a-z])")
_HORIZONTAL_SPACE = re.compile(r"[ \t\f\v ]+")
_SPACE_BEFORE_PUNCTUATION = re.compile(r"[ \t]+([;:,.?!)])")
_SPACE_AFTER_OPEN_PAREN = re.compile(r"\([ \t]+")
_BLANK_LINES = re.compile(r"\n{3,}")


def normalise(text: str) -> str:
    """NFKC, straight quotes, plain hyphens, single spaces, casefolded."""
    folded = unicodedata.normalize("NFKC", text).translate(_PUNCTUATION_MAP)
    return " ".join(folded.split()).casefold()


def keeps_hyphen(left_word: str) -> bool:
    return left_word.casefold() in _COMPOUND_PREFIXES


def join_broken_word(left: str, right: str) -> str | None:
    """Join two lines split inside a word ("assess-" + "ment"); None if they are not one."""
    match = re.search(r"([A-Za-z]+)-$", left)
    if match is None or not right[:1].islower():
        return None
    hyphen = "-" if keeps_hyphen(match.group(1)) else ""
    return left[:-1] + hyphen + right


def dehyphenate(text: str) -> str:
    def repair(match: re.Match[str]) -> str:
        hyphen = "-" if keeps_hyphen(match.group(1)) else ""
        return f"{match.group(1)}{hyphen}{match.group(2)}"

    return _BROKEN_WORD.sub(repair, text)


def clean_for_storage(text: str) -> str:
    """Repair PDF extraction artefacts but keep case and line structure."""
    text = dehyphenate(text.replace("\r\n", "\n"))
    text = _HORIZONTAL_SPACE.sub(" ", text)
    text = _SPACE_BEFORE_PUNCTUATION.sub(r"\1", text)
    text = _SPACE_AFTER_OPEN_PAREN.sub("(", text)
    text = "\n".join(line.strip() for line in text.split("\n"))
    return _BLANK_LINES.sub("\n\n", text).strip()


def strip_header(content: str) -> str:
    """A stored chunk is "<header line>\\n<body>"; return the body."""
    _, newline, body = content.partition("\n")
    return body if newline else content
