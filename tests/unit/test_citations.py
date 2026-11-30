from typing import Any

import pytest

from core.ask.citations import Citation, normalise_section, validate_citations
from tests.fakes import make_chunk

QUOTE = "An employer shall file monthly returns of tax deducted"
CHUNKS = [
    make_chunk(1, section_number="14"),
    make_chunk(
        2,
        section_number="30",
        section_title="Eligible deductions",
        body="Rent paid on the main residence is deductible up to the statutory limit each year.",
    ),
    make_chunk(
        3,
        section_number="Fourth Schedule",
        section_title=None,
        body="Table of rates applicable to chargeable income in the relevant year of assessment.",
    ),
    make_chunk(
        5,
        section_number="Fifth Schedule",
        section_title="Rates",
        body="(b) Next N2,200,000 at 15%; and (c) Next N9,000,000 at 18%.",
    ),
    make_chunk(
        4,
        short_name="ntaa-2025",
        act_name="Nigeria Tax Administration Act 2025",
        section_number="14",
        body="A different Act also has a section fourteen that covers other filing duties here.",
    ),
]


def cite(**fields: str) -> dict[str, str]:
    return {"act": "Test Tax Act 2025", "section": "14", "quote": QUOTE, **fields}


def validate(raw: list[Any], confidence: str = "high") -> tuple[list[Citation], str]:
    return validate_citations(raw, confidence, CHUNKS)


def test_valid_citation_gets_section_key_and_canonical_names() -> None:
    citations, confidence = validate([cite(act="tst-2025")])
    assert confidence == "high"
    assert citations == [Citation("Test Tax Act 2025", "14", QUOTE, "tst-2025-s14")]


@pytest.mark.parametrize(
    "act",
    ["Test Tax Act 2025", "test tax act 2025", "tst-2025", "TST 2025", "The Test Tax Act 2025"],
)
def test_act_aliases(act: str) -> None:
    citations, _ = validate([cite(act=act)])
    assert len(citations) == 1


def test_unknown_act_is_dropped() -> None:
    assert validate([cite(act="Companies Act 2020")]) == ([], "low")


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("30", "30"),
        ("Section 30", "30"),
        ("section 30(2)(a)", "30"),
        ("s. 30", "30"),
        ("30 (2)", "30"),
        ("Sections 30", "30"),
        ("14A", "14a"),
        ("Fourth Schedule", "fourth schedule"),
        ("the Fourth Schedule, Part II", "fourth schedule"),
        ("Schedule 4", "fourth schedule"),
        ("Introduction", "introduction"),
    ],
)
def test_section_normalisation(raw: str, expected: str) -> None:
    assert normalise_section(raw) == expected


def test_section_with_subsection_matches() -> None:
    quote = "Rent paid on the main residence is deductible"
    citations, _ = validate([cite(section="Section 30(2)(a)", quote=quote)])
    assert [c.section_key for c in citations] == ["tst-2025-s30"]


def test_schedule_citation() -> None:
    quote = "Table of rates applicable to chargeable income"
    citations, _ = validate([cite(section="Schedule 4", quote=quote)])
    assert citations[0].section == "Fourth Schedule"


def test_quote_under_five_words_is_dropped() -> None:
    assert validate([cite(quote="An employer shall file")]) == ([], "low")


def test_short_quote_with_a_figure_is_kept() -> None:
    citations, _ = validate([cite(section="Fifth Schedule", quote="Next N2,200,000 at 15%")])
    assert [(c.section, c.quote) for c in citations] == [
        ("Fifth Schedule", "Next N2,200,000 at 15%")
    ]


def test_figure_quote_under_three_words_is_dropped() -> None:
    assert validate([cite(section="Fifth Schedule", quote="at 15%")]) == ([], "low")


def test_fabricated_quote_is_dropped() -> None:
    fake = cite(quote="Employers must always file returns on the fifth of every month")
    assert validate([fake]) == ([], "low")


def test_real_quote_cited_to_the_wrong_section_is_dropped() -> None:
    assert validate([cite(section="30")]) == ([], "low")


def test_real_quote_cited_to_the_wrong_act_is_dropped() -> None:
    wrong_act = cite(act="Nigeria Tax Administration Act 2025")
    assert validate([wrong_act]) == ([], "low")


def test_quote_matching_survives_typography_and_case() -> None:
    quote = "AN EMPLOYER shall file   monthly\nreturns of tax deducted"
    assert len(validate([cite(quote=quote)])[0]) == 1


def test_header_line_is_not_evidence() -> None:
    header_quote = "Test Tax Act 2025, Section 14: Employer returns"
    assert validate([cite(quote=header_quote)]) == ([], "low")


def test_only_retrieved_chunks_count() -> None:
    unretrieved = "Zero rated supplies are listed in the First Schedule of the Act"
    assert validate([cite(quote=unretrieved)]) == ([], "low")


@pytest.mark.parametrize(
    "bad", [None, "text", 5, {"act": "x"}, {"act": 1, "section": "1", "quote": "a b c d e"}]
)
def test_malformed_items_are_dropped(bad: object) -> None:
    assert validate([bad]) == ([], "low")


def test_integer_section_is_accepted() -> None:
    citations, _ = validate([{"act": "tst-2025", "section": 14, "quote": QUOTE}])
    assert len(citations) == 1


@pytest.mark.parametrize("stated", ["high", "medium", "low"])
def test_all_valid_keeps_stated_confidence(stated: str) -> None:
    assert validate([cite()], stated)[1] == stated


@pytest.mark.parametrize(
    ("stated", "expected"), [("high", "medium"), ("medium", "low"), ("low", "low")]
)
def test_some_dropped_lowers_one_level(stated: str, expected: str) -> None:
    citations, confidence = validate([cite(), cite(section="30")], stated)
    assert len(citations) == 1
    assert confidence == expected


@pytest.mark.parametrize("stated", ["high", "medium", "low"])
def test_none_valid_is_low(stated: str) -> None:
    assert validate([cite(section="99")], stated) == ([], "low")


def test_no_citations_is_low() -> None:
    assert validate([], "high") == ([], "low")


def test_unknown_stated_confidence_is_low() -> None:
    assert validate([cite()], "certain")[1] == "low"


def test_duplicate_quote_is_one_citation_not_a_failure() -> None:
    citations, confidence = validate([cite(), cite(act="tst-2025")], "high")
    assert len(citations) == 1
    assert confidence == "high"
