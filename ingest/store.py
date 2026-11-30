"""Write one document and its chunks. Replacing a document is a single transaction."""

from collections.abc import Callable, Sequence

from sqlalchemy import Engine, delete, select
from sqlalchemy.orm import Session

from core.db.models import Chunk as ChunkRow
from core.db.models import Document
from ingest.chunk import Chunk
from ingest.manifest import ManifestEntry

EMBED_BATCH = 32
Embed = Callable[[Sequence[str]], list[list[float]]]


def embed_chunks(chunks: Sequence[Chunk], embed: Embed) -> list[list[float]]:
    vectors: list[list[float]] = []
    for start in range(0, len(chunks), EMBED_BATCH):
        batch = chunks[start : start + EMBED_BATCH]
        vectors.extend(embed([chunk.content for chunk in batch]))
    return vectors


def store_document(
    engine: Engine, entry: ManifestEntry, chunks: Sequence[Chunk], vectors: Sequence[list[float]]
) -> int:
    """Upsert the document on short_name, then replace its chunks. Returns the document id."""
    if len(chunks) != len(vectors):
        raise ValueError("one embedding per chunk is required")
    with Session(engine) as session, session.begin():
        document = session.scalar(select(Document).where(Document.short_name == entry.short_name))
        if document is None:
            document = Document(short_name=entry.short_name)
            session.add(document)
        document.act_name = entry.act_name
        document.source_file = entry.file
        document.year = entry.year
        document.effective_date = entry.effective_date
        document.source_version = entry.source_version
        session.flush()
        session.execute(delete(ChunkRow).where(ChunkRow.document_id == document.id))
        session.add_all(
            ChunkRow(
                document_id=document.id,
                chunk_index=chunk.chunk_index,
                section_key=chunk.section_key,
                part=chunk.part,
                chapter=chunk.chapter,
                section_number=chunk.section_number,
                section_title=chunk.section_title,
                page_start=chunk.page_start,
                page_end=chunk.page_end,
                content=chunk.content,
                embedding=vector,
            )
            for chunk, vector in zip(chunks, vectors, strict=True)
        )
        return document.id
