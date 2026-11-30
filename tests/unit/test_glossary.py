from core.retrieval.glossary import expand_query


def test_everyday_words_get_the_acts_wording() -> None:
    assert expand_query("Do I pay tax on Crypto?") == (
        "Do I pay tax on Crypto? (digital or virtual assets)"
    )


def test_each_expansion_is_added_once() -> None:
    assert expand_query("crypto or bitcoin, can they seize it?") == (
        "crypto or bitcoin, can they seize it? (digital or virtual assets; distrain)"
    )


def test_questions_without_glossary_words_are_unchanged() -> None:
    assert expand_query("What is the VAT rate?") == "What is the VAT rate?"


def test_only_whole_words_match() -> None:
    assert expand_query("Is a seizer liable?") == "Is a seizer liable?"
