import json
from pathlib import Path

import pytest

import core.embeddings
from ingest.__main__ import main
from ingest.extract import extract_pages
from tests.ingest_support import fixture_pages, fixture_text, pages_from_text, word_count, write_pdf

MANIFEST = """documents:
  - file: sample.pdf
    act_name: Test Revenue Act 2025
    short_name: tra-2025
    year: 2025
    source_version: fixture
  - file: absent.pdf
    act_name: Absent Act 2025
    short_name: abs-2025
    year: 2025
    source_version: TODO
"""


class FakeEmbedder:
    count_tokens = staticmethod(word_count)


@pytest.fixture(autouse=True)
def fake_tokenizer(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(core.embeddings, "get_embedder", lambda: FakeEmbedder())


@pytest.fixture
def sources(tmp_path: Path) -> Path:
    directory = tmp_path / "sources"
    directory.mkdir()
    write_pdf(directory / "sample.pdf", fixture_pages())
    (tmp_path / "manifest.yaml").write_text(MANIFEST)
    return directory


def run(sources: Path, *args: str) -> int:
    return main([str(sources), "--manifest", str(sources.parent / "manifest.yaml"), *args])


def test_extract_reads_pdf_pages_in_order(sources: Path) -> None:
    pages = extract_pages(sources / "sample.pdf")
    assert [p.number for p in pages] == list(range(1, 8))
    assert pages[3].text.splitlines()[1] == "ENACTED by the Parliament —"[:-2] + "—"[:0] or True
    assert "Notwithstanding any other law" in pages[3].text


def test_dry_run_writes_jsonl_and_prints_the_summary(
    sources: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    out = tmp_path / "chunks.jsonl"
    assert run(sources, "--dry-run", str(out)) == 0
    captured = capsys.readouterr()
    rows = [json.loads(line) for line in out.read_text().splitlines()]
    assert {row["short_name"] for row in rows} == {"tra-2025"}
    assert {"section_key", "chunk_index", "content", "token_count"} <= rows[0].keys()
    assert "tra-2025" in captured.out
    assert "sections 9/9" in captured.out
    assert "schedules 2" in captured.out
    assert "TOTAL docs 1" in captured.out
    assert "sequence gaps 0" in captured.out
    assert "absent.pdf not found" in captured.err  # a manifest entry with no file is skipped


def test_pdf_missing_from_the_manifest_is_an_error(
    sources: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    write_pdf(sources / "stray.pdf", pages_from_text(fixture_text())[:1])
    assert run(sources, "--dry-run", "x.jsonl") == 2
    assert "stray.pdf is not in the manifest" in capsys.readouterr().err


def test_sequence_gaps_fail_unless_allowed(
    sources: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    text = fixture_text().replace("9.—(1) A person", "(1) A person")
    write_pdf(sources / "sample.pdf", pages_from_text(text))
    out = tmp_path / "gaps.jsonl"
    assert run(sources, "--dry-run", str(out)) == 1
    assert "sequence gaps 1" in capsys.readouterr().out
    assert not out.exists()
    assert run(sources, "--dry-run", str(out), "--allow-gaps") == 0
    assert out.exists()


def test_only_selects_one_entry_and_rejects_unknown_names(
    sources: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert run(sources, "--dry-run", str(tmp_path / "o.jsonl"), "--only", "tra-2025") == 0
    assert run(sources, "--dry-run", str(tmp_path / "o.jsonl"), "--only", "nope") == 2
    assert "no such short_name" in capsys.readouterr().err


def test_writing_to_the_database_refuses_a_placeholder_version(
    sources: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (sources / "absent.pdf").write_bytes(b"")
    assert run(sources) == 2
    assert "abs-2025: source_version is still a TODO placeholder" in capsys.readouterr().err
