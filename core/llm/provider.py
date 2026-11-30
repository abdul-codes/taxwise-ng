"""The only seam between the app and a language-model vendor."""

from collections.abc import Iterator
from typing import Protocol


class LLMError(Exception):
    """The model could not be reached or the stream broke."""


class LLMProvider(Protocol):
    def stream(self, system: str, user: str) -> Iterator[str]:
        """Yield text deltas. Raises LLMError on failure."""
        ...
