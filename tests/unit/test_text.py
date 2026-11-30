# ruff: noqa: RUF001
from core.text import clean_for_storage, dehyphenate, join_broken_word, normalise


def test_normalise_unifies_quotes_dashes_and_case() -> None:
    assert normalise("“Pay As  You’ll—Earn”") == '"pay as you\'ll-earn"'


def test_normalise_applies_nfkc() -> None:
    assert normalise("ﬁne １２") == "fine 12"


def test_normalise_is_idempotent() -> None:
    once = normalise("A – B,\n\tC")
    assert normalise(once) == once == "a - b, c"


def test_normalise_drops_soft_hyphen_and_zero_width_space() -> None:
    assert normalise("assess­ment​") == "assessment"


def test_dehyphenate_joins_a_broken_word() -> None:
    assert dehyphenate("the assess-\nment of tax") == "the assessment of tax"


def test_dehyphenate_keeps_compound_hyphens_and_dashes() -> None:
    assert dehyphenate("mid-\nstream gas") == "mid-stream gas"
    assert dehyphenate("range 1 -\nunder") == "range 1 -\nunder"
    assert dehyphenate("end-\nPart") == "end-\nPart"  # capital next line: not a split word


def test_join_broken_word() -> None:
    assert join_broken_word("assess-", "ment of tax") == "assessment of tax"
    assert join_broken_word("non-", "resident") == "non-resident"
    assert join_broken_word("complete.", "next") is None
    assert join_broken_word("assess-", "Ment") is None


def test_clean_for_storage_keeps_case_and_lines() -> None:
    raw = "Tax  Act ,\tSection 3 :\n(  a ) the person ;\n\n\n\nNext"
    assert clean_for_storage(raw) == "Tax Act, Section 3:\n(a) the person;\n\nNext"
