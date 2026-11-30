import pytest

from core.ask.stream_parser import EMPTY_TAIL, StreamParser, Tail, parse_tail
from core.llm.prompt import SENTINEL

TAIL_JSON = (
    '{"citations":[{"act":"A","section":"1","quote":"one two three four five"}],'
    '"confidence":"high"}'
)
FULL = f"Rent counts.\n{SENTINEL}\n{TAIL_JSON}"


def run(deltas: list[str]) -> tuple[list[str], str, Tail]:
    parser = StreamParser()
    emitted = [parser.feed(d) for d in deltas]
    rest, tail = parser.finish()
    return emitted, "".join(emitted) + rest, tail


@pytest.mark.parametrize("cut", range(len(FULL) + 1))
def test_sentinel_split_at_every_position(cut: int) -> None:
    _, text, tail = run([FULL[:cut], FULL[cut:]])
    assert text == "Rent counts."
    assert tail == parse_tail(TAIL_JSON)
    assert tail.citations[0]["act"] == "A"


def test_one_character_at_a_time() -> None:
    _, text, tail = run(list(FULL))
    assert text == "Rent counts."
    assert tail.confidence == "high"


def test_text_is_emitted_before_the_sentinel_arrives() -> None:
    emitted, _, _ = run(["Hello ", "world, this ", "is it.", f"\n{SENTINEL}{TAIL_JSON}"])
    assert emitted[0] == "Hello"  # trailing space held until it is known to be inside the text
    assert emitted[1].startswith(" world")


def test_partial_sentinel_is_held_back() -> None:
    parser = StreamParser()
    assert parser.feed("Answer <<<CIT") == "Answer"
    assert parser.feed("ATIONS>>>{}") == ""


def test_false_alarm_partial_sentinel_is_released() -> None:
    parser = StreamParser()
    assert parser.feed("a <<") == "a"
    assert parser.feed("x b") == " <<x b"


def test_no_sentinel_gives_all_text_and_low_confidence() -> None:
    _, text, tail = run(["Just an answer, ", "no citations."])
    assert text == "Just an answer, no citations."
    assert tail == EMPTY_TAIL
    assert tail.confidence == "low"


@pytest.mark.parametrize(
    "raw",
    ["not json", "", "[1, 2]", '{"citations": "x"}', '{"confidence": "high"}', '{"citations": ['],
)
def test_invalid_tail_gives_no_citations(raw: str) -> None:
    _, text, tail = run(["Answer.\n", SENTINEL, "\n", raw])
    assert text == "Answer."
    assert tail == EMPTY_TAIL


def test_sentinel_at_the_very_end() -> None:
    _, text, tail = run(["Answer.\n", SENTINEL])
    assert text == "Answer."
    assert tail == EMPTY_TAIL


def test_unknown_confidence_type_becomes_low() -> None:
    assert parse_tail('{"citations": [], "confidence": 3}').confidence == "low"


def test_json_in_code_fence_is_accepted() -> None:
    tail = parse_tail(f"```json\n{TAIL_JSON}\n```")
    assert tail.confidence == "high"
    assert len(tail.citations) == 1


def test_leading_whitespace_is_dropped() -> None:
    _, text, _ = run(["\n\n  ", "Hello.", f"\n{SENTINEL}{{}}"])
    assert text == "Hello."


def test_interior_newlines_survive() -> None:
    _, text, _ = run(["One.\n\nTwo.\n", SENTINEL, TAIL_JSON])
    assert text == "One.\n\nTwo."
