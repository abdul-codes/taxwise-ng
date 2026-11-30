"""Page text from a PDF with pypdf."""

import logging
from dataclasses import dataclass
from pathlib import Path

from pypdf import PdfReader

logger = logging.getLogger(__name__)

MIN_PAGE_CHARS = 30


@dataclass(frozen=True)
class Page:
    number: int  # 1-based PDF page, not the printed page label
    text: str

    @property
    def is_empty(self) -> bool:
        return len(self.text.strip()) < MIN_PAGE_CHARS


def extract_pages(path: Path) -> list[Page]:
    reader = PdfReader(path)
    pages = [Page(number, page.extract_text() or "") for number, page in enumerate(reader.pages, 1)]
    for page in pages:
        if page.is_empty:
            logger.warning(
                "%s: page %d has almost no text (scanned or blank)", path.name, page.number
            )
    return pages
