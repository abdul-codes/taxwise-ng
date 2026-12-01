import pytest

from core.text import normalise
from ingest.arrangement import parse_arrangement, split_regions
from ingest.chunk import Chunk, Limits
from ingest.clean import (
    Line,
    clean_pages,
    header_pattern,
    rejoin_kerned_caps,
    strip_repeated_lines,
)
from ingest.extract import Page
from ingest.pipeline import DocumentResult, process_pages
from ingest.structure import detect_structure, split_guidance
from tests.ingest_support import (
    ACT_NAME,
    SHORT_NAME,
    entry,
    fixture_pages,
    fixture_text,
    pages_from_text,
    word_count,
)

SMALL = Limits(max_tokens=60, hard_cap=70, min_tokens=20)


@pytest.fixture(scope="module")
def result() -> DocumentResult:
    return process_pages(fixture_pages(), entry(), word_count, SMALL)


def section_chunks(result: DocumentResult, key: str) -> list[Chunk]:
    return [chunk for chunk in result.chunks if chunk.section_key == f"{SHORT_NAME}-{key}"]


def section_text(result: DocumentResult, key: str) -> str:
    return "\n".join(chunk.content for chunk in section_chunks(result, key))


def test_running_headers_are_removed_in_both_orders() -> None:
    lines = clean_pages(fixture_pages(), ACT_NAME, 2025)
    text = "\n".join(line.text for line in lines)
    assert "No . 9" not in text
    assert "Test Revenue Act , 2025" not in text
    assert "A 12" not in text


def test_header_removal_keeps_body_mentions_of_the_act() -> None:
    page = Page(
        1, "A  12 2025 No . 9 Test  Revenue  Act , 2025\nRead the Test Revenue Act, 2025 now"
    )
    assert [line.text for line in clean_pages([page], ACT_NAME, 2025)] == [
        "Read the Test Revenue Act, 2025 now"
    ]


def test_line_break_hyphens_are_joined() -> None:
    lines = clean_pages(fixture_pages(), ACT_NAME, 2025)
    assert any("The assessment of tax" in line.text for line in lines)


def test_arrangement_handles_split_blocks_wraps_and_trailing_numbers() -> None:
    lines = clean_pages(fixture_pages(), ACT_NAME, 2025)
    arrangement_lines, body = split_regions(lines)
    titles = parse_arrangement(arrangement_lines).titles
    assert titles == {
        1: "Objective of the Act",
        2: "Application",
        3: "Meaning of terms",  # wrapped over two lines inside a block of titles
        4: "Registration of taxpayers",
        5: "Returns by taxpayers",
        6: "Rates of tax on benefits",
        7: "Assessment of tax",
        8: "Savings provisions",  # number printed after the title
        9: "Penalty for breach",
    }
    assert body[0].text.startswith("CHAPTER ONE")


def test_arrangement_ends_at_misspelt_enacting_words() -> None:
    lines = [
        Line("ARRANGEMENT OF  SECTIONS", 1),
        Line("1. Objective", 1),
        Line("ENECTED by the National Assembly of the Federal Republic of Nigeria -", 2),
        Line("1. The objective of this Act is to provide a unified fiscal legislation", 2),
    ]
    arrangement_lines, body = split_regions(lines)
    assert parse_arrangement(arrangement_lines).titles == {1: "Objective"}
    assert body == lines[3:]


def test_arrangement_splits_entry_glued_to_heading() -> None:
    lines = [
        Line("1. Proof of claims", 1),
        Line("Part VIII - Ascertainment of Chargeable", 1),
        Line("Gains2. Chargeable gains", 1),
        Line("3. Chargeable assets", 1),
    ]
    assert parse_arrangement(lines).titles == {
        1: "Proof of claims",
        2: "Chargeable gains",
        3: "Chargeable assets",
    }


def test_arrangement_skips_wrapped_part_headings() -> None:
    lines = [
        Line("1. Ascertainment of total profits of companies", 1),
        Line("Part VII - Ascertainment of Total Income of", 1),
        Line("an Individual", 1),
        Line("2. Total income of an individual", 1),
        Line("Part VI - Ascertainment of Total Profits of", 1),
        Line("Companies", 1),
        Line("3. Presumptive taxation", 1),
    ]
    assert parse_arrangement(lines).titles == {
        1: "Ascertainment of total profits of companies",
        2: "Total income of an individual",
        3: "Presumptive taxation",
    }


def test_arrangement_missing_returns_everything_as_body() -> None:
    lines = [Line("1. Something", 1)]
    assert split_regions(lines) == ([], lines)


def test_all_sections_and_schedules_found(result: DocumentResult) -> None:
    assert (result.expected_sections, result.found_sections, result.titles_matched) == (9, 9, 9)
    assert result.schedules == 2
    assert result.missing == []
    assert not result.has_gaps
    assert result.warnings == []


def test_every_section_start_format_is_recognised(result: DocumentResult) -> None:
    assert section_text(result, "s1").endswith(
        "The objective of this Act is to raise revenue."
    )  # "1. X"
    assert "(1) This Act applies" in section_text(result, "s2")  # "2.—(1)"
    assert "Terms used in this Act" in section_text(result, "s3")  # "3.Terms"
    assert "\nNotwithstanding any other law" in section_text(result, "s4")  # "4. . X"
    assert "(1) A taxpayer shall deliver" in section_text(result, "s5")  # mid-line start


def test_numbered_list_inside_a_section_is_not_a_section(result: DocumentResult) -> None:
    text = section_text(result, "s5")
    for item in ("1. Name of the taxpayer;", "2. Address of the taxpayer;", "6. the amount due."):
        assert item in text
    assert "(2) The return shall be signed." in text
    assert len({chunk.section_key for chunk in result.chunks}) == 9 + 2


def test_titles_are_joined_by_number(result: DocumentResult) -> None:
    titles = {
        c.section_number: c.section_title for c in result.chunks if c.section_number.isdigit()
    }
    assert titles["3"] == "Meaning of terms"
    assert titles["8"] == "Savings provisions"


def test_parts_restart_inside_each_chapter(result: DocumentResult) -> None:
    where = {c.section_number: (c.chapter, c.part) for c in result.chunks}
    assert where["1"] == ("CHAPTER ONE", "PART I — GENERAL")
    assert where["4"] == ("CHAPTER ONE", "PART II — REGISTRATION")
    assert where["6"] == ("CHAPTER TWO — CHARGE TO TAX", "PART I — RATES")
    assert where["8"] == ("CHAPTER TWO — CHARGE TO TAX", "PART II — ADMINISTRATION")


def test_marginal_notes_are_removed(result: DocumentResult) -> None:
    assert "Objective of\nthe Act" not in section_text(result, "s3")
    assert "the Act" not in section_text(result, "s3").split("\n", 1)[1]


def test_displaced_page_blocks_are_put_back_in_order(result: DocumentResult) -> None:
    assert "Nothing in this Act" in section_text(result, "s8")
    assert "A person who breaches this Act" in section_text(result, "s9")


def test_hyphenated_words_are_repaired_in_chunks(result: DocumentResult) -> None:
    text = section_text(result, "s7")
    assert "The assessment of tax" in text
    assert "mid-stream" in text


def test_schedules_are_their_own_units(result: DocumentResult) -> None:
    first = section_chunks(result, "sch1")
    assert [c.section_number for c in first] == ["First Schedule"]
    assert first[0].section_title == "Determination of rates"
    assert first[0].part is None and first[0].chapter is None
    assert "Next 2,200,000\n15%" in first[0].content  # table rows keep their lines
    second = section_chunks(result, "sch2")
    assert second[0].section_number == "Second Schedule"
    assert "Name of taxpayer" in second[0].content


def test_every_chunk_starts_with_its_header(result: DocumentResult) -> None:
    for chunk in result.chunks:
        label = chunk.section_number
        label = f"Section {label}" if label.isdigit() else label
        expected = f"{ACT_NAME}, {label}"
        if chunk.section_title:
            expected += f": {chunk.section_title}"
        assert chunk.content.split("\n", 1)[0] == expected


def test_long_section_splits_on_subsections_within_the_cap(result: DocumentResult) -> None:
    chunks = section_chunks(result, "s6")
    assert len(chunks) > 3
    assert all(chunk.token_count <= SMALL.max_tokens for chunk in chunks)
    # splits fall on subsection boundaries before any sentence is cut
    starts = [chunk.content.split("\n")[1][:3] for chunk in chunks[:4]]
    assert starts == ["(1)", "(2)", "(3)", "(5)"] or starts[:3] == ["(1)", "(2)", "(3)"]
    assert all(c.content.count("Section 6") == 1 for c in chunks)


def test_oversized_subsection_splits_on_words_without_losing_text(result: DocumentResult) -> None:
    text = " ".join(c.content.split("\n", 1)[1] for c in section_chunks(result, "s6"))
    assert "until the whole amount is paid" in text
    assert "(5) A person who fails" in text


def test_token_cap_is_respected_and_no_chunk_spans_sections(result: DocumentResult) -> None:
    assert result.max_tokens <= SMALL.hard_cap
    for chunk in result.chunks:
        assert chunk.token_count == word_count(chunk.content)
        others = [
            f"Section {n}:" for n in range(1, 10) if f"Section {n}:" not in chunk.content[:60]
        ]
        assert not any(marker in chunk.content for marker in others)


def test_chunks_are_numbered_in_document_order(result: DocumentResult) -> None:
    assert [c.chunk_index for c in result.chunks] == list(range(len(result.chunks)))


def test_page_range_follows_the_text(result: DocumentResult) -> None:
    assert section_chunks(result, "s2")[0].page_start == 4
    assert section_chunks(result, "s9")[0].page_end == 6
    assert all(c.page_end >= c.page_start for c in result.chunks)


def test_missing_section_is_reported_as_a_gap() -> None:
    text = fixture_text().replace(
        "4. . Notwithstanding any other law, every taxpayer shall register. 5.—(1) A taxpayer",
        "5.—(1) A taxpayer",
    )
    result = process_pages(pages_from_text(text), entry(), word_count, SMALL)
    assert result.missing == [4]
    assert result.has_gaps
    assert (result.expected_sections, result.found_sections) == (9, 8)
    assert result.warnings == ["sections not found: 4"]
    # sections after the gap are still found and keep their own text
    assert "Nothing in this Act" in section_text(result, "s8")


def test_trailing_gap_and_ranges_are_reported() -> None:
    text = fixture_text().replace("9.—(1) A person", "(1) A person")
    result = process_pages(pages_from_text(text), entry(), word_count, SMALL)
    assert result.missing == [9]


def test_lowercase_section_start_is_retried_before_declaring_a_gap() -> None:
    text = fixture_text().replace("3.Terms used", "3.terms used")
    result = process_pages(pages_from_text(text), entry(), word_count, SMALL)
    assert result.missing == []
    assert result.found_sections == 9


def test_schedule_heading_in_prose_is_not_a_schedule() -> None:
    result = process_pages(fixture_pages(), entry(), word_count, SMALL)
    assert result.schedules == 2  # the line "First Schedule." inside section 3 is text


def test_bill_certificate_after_the_last_schedule_is_cut() -> None:
    text = (
        fixture_text()
        + "=== page 8 ===\nSCHEDULE TO THE TEST REVENUE BILL , 2025\nClerk of Parliament\n"
    )
    result = process_pages(pages_from_text(text), entry(), word_count, SMALL)
    assert "Clerk of Parliament" not in "\n".join(c.content for c in result.chunks)


def test_no_arrangement_still_chunks_with_a_warning() -> None:
    pages = [Page(1, "1. First clause here.\n2. Second clause here.\n")]
    result = process_pages(pages, entry(), word_count, SMALL)
    assert result.warnings == ["no Arrangement of Sections found: section titles will be empty"]
    assert result.found_sections == 2
    assert result.titles_matched == 0


def test_detect_structure_without_total_stops_at_first_stuck_number() -> None:
    body = [Line("1. One here.", 1), Line("3. Three here.", 1)]
    structure = detect_structure(body, {}, 0)
    assert [u.number for u in structure.units] == ["1"]
    assert structure.missing == []


def test_normalised_chunk_text_matches_a_model_quote(result: DocumentResult) -> None:
    quote = "“Nothing in this Act affects rights acquired before commencement.”"
    assert normalise(quote).strip('"') in normalise(section_text(result, "s8"))


GUIDANCE = """INTRODUCTION
This note explains how the levy works for freelancers.
It applies from January.
1.1 Who must pay
Every freelancer earning above the threshold must pay.
Records must be kept.
HOW TO FILE
File online before the deadline.
"""


def test_guidance_chunks_by_heading() -> None:
    pages = [Page(1, GUIDANCE)]
    guidance = entry(kind="guidance", short_name="g-1", act_name="Levy Note")
    result = process_pages(pages, guidance, word_count, SMALL)
    assert [c.section_number for c in result.chunks] == [
        "INTRODUCTION",
        "1.1 Who must pay",
        "HOW TO FILE",
    ]
    assert [c.section_key for c in result.chunks] == ["g-1-h1", "g-1-h2", "g-1-h3"]
    assert result.chunks[1].content.startswith("Levy Note, 1.1 Who must pay\nEvery freelancer")
    assert not result.has_gaps


def test_guidance_text_before_the_first_heading_gets_a_default() -> None:
    units = split_guidance([Line("some words before any heading.", 1), Line("HEADING", 1)])
    assert [u.number for u in units] == ["Introduction"]


def test_repeated_footer_lines_are_stripped_for_guidance() -> None:
    topics = ["alpha", "beta", "gamma", "delta"]
    pages = [Page(n, f"About {t}\nRevenue Guide page {n}") for n, t in enumerate(topics, 1)]
    assert [p.text for p in strip_repeated_lines(pages)] == [f"About {t}" for t in topics]


def test_section_start_after_stray_backtick() -> None:
    body = [Line("1. First section.", 1), Line("`2. (1) Cost oil shall be allocated.", 1)]
    structure = detect_structure(body, {1: "First", 2: "Cost oil"}, 2)
    assert [unit.key for unit in structure.units] == ["s1", "s2"]
    assert structure.missing == []


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("CHAPTER 1 - OBJECTIVE AND APPLICA TION", "CHAPTER 1 - OBJECTIVE AND APPLICATION"),
        ("THE NA TIONAL LOTTERY ACT, TO CONSOLIDA TE", "THE NATIONAL LOTTERY ACT, TO CONSOLIDATE"),
        ("RELA TING TO TAXA TION", "RELATING TO TAXATION"),
        ("PAY A TAX ON DATA TABLES", "PAY A TAX ON DATA TABLES"),
        ("V AT shall be charged", "VAT shall be charged"),
        ("Value Added Tax (V A T) and VA T and VAT", "Value Added Tax (VAT) and VAT and VAT"),
        ("P ART II - REMITTANCES", "PART II - REMITTANCES"),
        ("recovered in U S dollars", "recovered in US dollars"),
    ],
)
def test_kerned_capitals_are_rejoined(raw: str, expected: str) -> None:
    assert rejoin_kerned_caps(raw) == expected


def test_schedule_title_found_after_a_block_of_section_references() -> None:
    body = [
        Line("1. Only section.", 1),
        Line("FIRST SCHEDULE", 2),
        Line("Sections 18(4)(b), 27(1), (2),", 2),
        Line("28(2)(b)(iii), 39(a), (b), 41(1)(b),", 2),
        Line("43(1)(b), (2), 68(1)(d), 71(1)(a), (c), (4),", 2),
        Line("190(1)(a)(iv), (b)(ii) and (c)(i)", 2),
        Line("CAPITAL ALLOWANCE", 2),
        Line("1. For the purposes of this Part.", 2),
    ]
    structure = detect_structure(body, {1: "Only"}, 1)
    schedule = structure.units[-1]
    assert schedule.key == "sch1"
    assert schedule.title == "Capital allowance"


@pytest.mark.parametrize(
    "header",
    [
        "A  234         2025 No. 4 Nigeria Revenue Service (Establishment) Act, 2025",
        "2025  No. 4         A  235Nigeria Revenue Service (Establishment) Act, 2025",
    ],
)
def test_header_with_brackets_in_the_act_name_is_stripped(header: str) -> None:
    pattern = header_pattern("Nigeria Revenue Service (Establishment) Act 2025", 2025)
    assert pattern.match(header)
