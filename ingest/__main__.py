"""uv run python -m ingest ./data/sources [--dry-run out.jsonl] [--allow-gaps] [--only NAME]"""

import argparse
import json
import logging
import sys
from collections.abc import Sequence
from dataclasses import asdict
from pathlib import Path

from ingest.manifest import DEFAULT_MANIFEST, ManifestEntry, load_manifest
from ingest.pipeline import DocumentResult, process_pdf

EXIT_GAPS = 1
EXIT_ERROR = 2


def parse_args(argv: Sequence[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="python -m ingest", description=__doc__)
    parser.add_argument("sources", type=Path, help="directory holding the PDFs")
    parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    parser.add_argument(
        "--dry-run",
        type=Path,
        metavar="OUT.jsonl",
        help="write chunks to a JSONL file; needs no database and no embeddings",
    )
    parser.add_argument("--allow-gaps", action="store_true", help="don't fail on sequence gaps")
    parser.add_argument("--only", metavar="SHORT_NAME", help="process one manifest entry")
    return parser.parse_args(argv)


def select_entries(args: argparse.Namespace) -> tuple[list[ManifestEntry], list[str]]:
    """Entries to process, plus errors. Missing files are warnings, unlisted PDFs errors."""
    entries = load_manifest(args.manifest)
    errors: list[str] = []
    listed = {entry.file for entry in entries}
    for pdf in sorted(args.sources.glob("*.pdf")):
        if pdf.name not in listed:
            errors.append(f"{pdf.name} is not in the manifest")
    if args.only:
        entries = [entry for entry in entries if entry.short_name == args.only]
        if not entries:
            errors.append(f"--only {args.only}: no such short_name in the manifest")
    present: list[ManifestEntry] = []
    for entry in entries:
        if (args.sources / entry.file).is_file():
            present.append(entry)
        else:
            print(f"warning: {entry.file} not found, skipping {entry.short_name}", file=sys.stderr)
    return present, errors


def summary_line(result: DocumentResult) -> str:
    entry = result.entry
    sections = f"{result.found_sections}/{result.expected_sections}"
    titles = f"{result.titles_matched}/{result.found_sections}"
    return (
        f"{entry.short_name:<11} pages {result.pages:>3}  empty {result.empty_pages}  "
        f"sections {sections}  titles {titles}  schedules {result.schedules}  "
        f"chunks {len(result.chunks)}  max tokens {result.max_tokens}"
    )


def write_jsonl(path: Path, results: Sequence[DocumentResult]) -> None:
    with path.open("w", encoding="utf-8") as out:
        for result in results:
            for chunk in result.chunks:
                row = {"short_name": result.entry.short_name, **asdict(chunk)}
                out.write(json.dumps(row, ensure_ascii=False) + "\n")


def store_all(results: Sequence[DocumentResult]) -> None:
    # Imported here so --dry-run never touches settings, the database or the model weights.
    from core.config import get_settings
    from core.db.engine import build_engine
    from core.embeddings import get_embedder
    from ingest.store import embed_chunks, store_document

    url = get_settings().direct_database_url
    if url is None:
        raise SystemExit("DIRECT_DATABASE_URL is required to write to the database")
    engine = build_engine(url)
    embedder = get_embedder()
    for result in results:
        vectors = embed_chunks(result.chunks, embedder.embed_documents)
        store_document(engine, result.entry, result.chunks, vectors)
        print(f"stored {result.entry.short_name}: {len(result.chunks)} chunks")


def main(argv: Sequence[str] | None = None) -> int:
    logging.basicConfig(level=logging.WARNING, format="warning: %(message)s")
    args = parse_args(argv)
    entries, errors = select_entries(args)
    if not args.dry_run:
        errors += [
            f"{entry.short_name}: source_version is still a TODO placeholder"
            for entry in entries
            if entry.has_placeholder_version
        ]
    if errors:
        for error in errors:
            print(f"error: {error}", file=sys.stderr)
        return EXIT_ERROR

    from core.embeddings import get_embedder

    count = get_embedder().count_tokens
    results = [process_pdf(args.sources / entry.file, entry, count) for entry in entries]
    for result in results:
        print(summary_line(result))
        for warning in result.warnings:
            print(f"  warning: {warning}", file=sys.stderr)
    gaps = sum(len(result.missing) for result in results)
    chunks = sum(len(result.chunks) for result in results)
    empty = sum(result.empty_pages for result in results)
    print(
        f"TOTAL docs {len(results)}  chunks {chunks:,}  empty pages {empty}  sequence gaps {gaps}"
    )
    if gaps and not args.allow_gaps:
        print("error: sequence gaps found; nothing was written (use --allow-gaps)", file=sys.stderr)
        return EXIT_GAPS
    if args.dry_run:
        write_jsonl(args.dry_run, results)
    else:
        store_all(results)
    return 0


if __name__ == "__main__":
    sys.exit(main())
