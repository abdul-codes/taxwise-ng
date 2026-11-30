"""Everyday words that the Acts never use, mapped to the Acts' own wording.

Matching words append the Act's terms to the search text, so both vector and full-text search
can find the section. Keep entries few and exact: each one was added for a measured miss in
evals/, and a wrong entry pulls in the wrong sections for every question that uses the word.
"""

import re

GLOSSARY: dict[str, str] = {
    "crypto": "digital or virtual assets",
    "cryptocurrency": "digital or virtual assets",
    "bitcoin": "digital or virtual assets",
    "seize": "distrain",
    "seizure": "distrain",
    "medicine": "pharmaceutical products",
    "medicines": "pharmaceutical products",
    "drugs": "pharmaceutical products",
}

_WORD = re.compile(r"[a-z]+")


def expand_query(question: str) -> str:
    """The question plus, in brackets, the Act wording for any glossary words it uses."""
    words = _WORD.findall(question.casefold())
    extra = list(dict.fromkeys(GLOSSARY[word] for word in words if word in GLOSSARY))
    return f"{question} ({'; '.join(extra)})" if extra else question
