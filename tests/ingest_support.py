"""Shared helpers for the ingest tests."""

import re
from pathlib import Path

from ingest.extract import Page
from ingest.manifest import ManifestEntry

FIXTURE = Path(__file__).parent / "fixtures" / "ingest" / "sample_act.txt"

ACT_NAME = "Test Revenue Act 2025"
SHORT_NAME = "tra-2025"


def entry(**overrides: object) -> ManifestEntry:
    fields: dict[str, object] = {
        "file": "sample.pdf",
        "act_name": ACT_NAME,
        "short_name": SHORT_NAME,
        "year": 2025,
        "source_version": "fixture",
    }
    return ManifestEntry.model_validate({**fields, **overrides})


def fixture_text() -> str:
    return FIXTURE.read_text(encoding="utf-8")


def pages_from_text(text: str) -> list[Page]:
    """Split a fixture on "=== page N ===" marker lines."""
    parts = re.split(r"^=== page \d+ ===\n", text, flags=re.MULTILINE)[1:]
    return [Page(number, body) for number, body in enumerate(parts, 1)]


def fixture_pages() -> list[Page]:
    return pages_from_text(fixture_text())


def word_count(text: str) -> int:
    """A stand-in tokenizer: one token per word."""
    return len(text.split())


def write_pdf(path: Path, pages: list[Page]) -> None:
    """A minimal text-only PDF, enough for pypdf to read lines back in order."""

    def escape(line: str) -> str:
        return line.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")

    objects: list[bytes] = [b"<< /Type /Catalog /Pages 2 0 R >>"]
    kids = " ".join(f"{3 + 2 * i} 0 R" for i in range(len(pages)))
    objects.append(f"<< /Type /Pages /Kids [{kids}] /Count {len(pages)} >>".encode())
    font_id = 3 + 2 * len(pages)
    for i, page in enumerate(pages):
        body = "BT /F1 10 Tf 12 TL 40 760 Td\n"
        body += "\n".join(f"({escape(line)}) Tj T*" for line in page.text.splitlines())
        body += "\nET"
        objects.append(
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents {4 + 2 * i} 0 R "
            f"/Resources << /Font << /F1 {font_id} 0 R >> >> >>".encode()
        )
        data = body.encode("cp1252")
        objects.append(b"<< /Length %d >>\nstream\n%s\nendstream" % (len(data), data))
    objects.append(
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>"
    )

    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for number, obj in enumerate(objects, 1):
        offsets.append(len(out))
        out += b"%d 0 obj\n%s\nendobj\n" % (number, obj)
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1)
    for offset in offsets:
        out += b"%010d 00000 n \n" % offset
    out += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (
        len(objects) + 1,
        xref,
    )
    path.write_bytes(bytes(out))
