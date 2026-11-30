"""Hybrid search: pgvector cosine top 20, full-text (OR) top 20, fused with weighted RRF."""

from collections.abc import Callable, Sequence
from dataclasses import dataclass

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from core.db.models import Chunk, Document
from core.retrieval.fusion import fuse
from core.retrieval.glossary import expand_query

TOP_N = 20
# Full text is the weaker signal on this corpus (evals/results.md), so it counts half.
VECTOR_WEIGHT = 1.0
FULLTEXT_WEIGHT = 0.5

EmbedQuery = Callable[[str], list[float]]

_VECTOR_SQL = text("SELECT id FROM chunks ORDER BY embedding <=> CAST(:vec AS vector), id LIMIT :n")

# plainto_tsquery ANDs every term, which finds nothing for a sentence-style question, so the
# terms are ORed instead. ts_rank_cd has no inverse document frequency, so a term found in
# nearly every chunk ("tax", "pay") would rank long generic sections first: terms in more than
# MAX_DF_RATIO of chunks are dropped (never below MIN_DF chunks, so small corpora keep all).
# An all-stop-word or all-common question gives no rows, and search falls back to vectors.
MAX_DF_RATIO = 0.05
MIN_DF = 10
_FULLTEXT_SQL = text(
    """
    WITH terms AS (
      SELECT DISTINCT unnest(tsvector_to_array(to_tsvector('english', :question))) AS term
    ), total AS (
      SELECT count(*) AS n FROM chunks
    ), kept AS (
      SELECT term FROM terms, total
      WHERE (SELECT count(*) FROM chunks WHERE tsv @@ quote_literal(term)::tsquery)
            <= greatest(:max_df_ratio * total.n, :min_df)
    ), tq AS (
      SELECT string_agg(quote_literal(term), ' | ')::tsquery AS query FROM kept
      HAVING count(*) > 0
    )
    SELECT c.id
    FROM chunks c, tq
    WHERE c.tsv @@ tq.query
    ORDER BY ts_rank_cd(c.tsv, tq.query, 32) DESC, c.id
    LIMIT :n
    """
)


@dataclass(frozen=True)
class RetrievedChunk:
    id: int
    short_name: str
    act_name: str
    section_key: str
    section_number: str
    section_title: str | None
    content: str


def vector_search(session: Session, vector: Sequence[float], limit: int = TOP_N) -> list[int]:
    rows = session.execute(_VECTOR_SQL, {"vec": str(list(vector)), "n": limit})
    return [row[0] for row in rows]


def fulltext_search(session: Session, question: str, limit: int = TOP_N) -> list[int]:
    params = {"question": question, "n": limit, "max_df_ratio": MAX_DF_RATIO, "min_df": MIN_DF}
    rows = session.execute(_FULLTEXT_SQL, params)
    return [row[0] for row in rows]


def load_chunks(session: Session, ids: Sequence[int]) -> list[RetrievedChunk]:
    """Chunks for `ids`, in the same order."""
    if not ids:
        return []
    rows = session.execute(
        select(
            Chunk.id,
            Document.short_name,
            Document.act_name,
            Chunk.section_key,
            Chunk.section_number,
            Chunk.section_title,
            Chunk.content,
        )
        .join(Document, Document.id == Chunk.document_id)
        .where(Chunk.id.in_(ids))
    )
    by_id = {row[0]: RetrievedChunk(*row) for row in rows}
    return [by_id[chunk_id] for chunk_id in ids if chunk_id in by_id]


def retrieve(session: Session, question: str, embed_query: EmbedQuery) -> list[RetrievedChunk]:
    question = expand_query(question)
    vector_ids = vector_search(session, embed_query(question))
    fulltext_ids = fulltext_search(session, question)
    rankings = [vector_ids, fulltext_ids]
    return load_chunks(session, fuse(rankings, weights=[VECTOR_WEIGHT, FULLTEXT_WEIGHT]))
