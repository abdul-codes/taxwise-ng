"""Initial schema."""

from alembic import op

revision = "0001_initial"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")

    op.execute("""
        CREATE TABLE documents (
            id              serial PRIMARY KEY,
            act_name        text NOT NULL,
            short_name      text NOT NULL UNIQUE,
            source_file     text NOT NULL,
            year            integer NOT NULL,
            effective_date  date,
            source_version  text NOT NULL
        )
    """)

    op.execute("""
        CREATE TABLE chunks (
            id              serial PRIMARY KEY,
            document_id     integer NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
            chunk_index     integer NOT NULL,
            section_key     text NOT NULL,
            part            text,
            chapter         text,
            section_number  text NOT NULL,
            section_title   text,
            page_start      integer NOT NULL,
            page_end        integer NOT NULL,
            content         text NOT NULL,
            tsv             tsvector GENERATED ALWAYS AS (
                setweight(to_tsvector('english', coalesce(section_title, '')), 'A') ||
                setweight(to_tsvector('english', content), 'B')
            ) STORED,
            embedding       vector(384) NOT NULL,
            UNIQUE (document_id, chunk_index),
            CHECK (page_end >= page_start)
        )
    """)
    op.execute("""
        CREATE INDEX chunks_embedding_hnsw
        ON chunks USING hnsw (embedding vector_cosine_ops)
    """)
    op.execute("CREATE INDEX chunks_tsv_gin ON chunks USING gin (tsv)")
    op.execute("CREATE INDEX chunks_section_key ON chunks (section_key)")

    op.execute("""
        CREATE TABLE queries (
            id                   bigserial PRIMARY KEY,
            created_at           timestamptz NOT NULL DEFAULT now(),
            question             text NOT NULL,
            retrieved_chunk_ids  integer[] NOT NULL DEFAULT '{}',
            answer               text NOT NULL,
            citations            jsonb NOT NULL DEFAULT '[]',
            confidence           text NOT NULL
                                 CHECK (confidence IN ('high', 'medium', 'low')),
            latency_ms           integer NOT NULL,
            ip_hash              text NOT NULL
        )
    """)

    op.execute("""
        CREATE TABLE rate_limits (
            ip_hash       text NOT NULL,
            window_start  timestamptz NOT NULL,
            count         integer NOT NULL DEFAULT 0,
            PRIMARY KEY (ip_hash, window_start)
        )
    """)


def downgrade() -> None:
    op.execute("DROP TABLE rate_limits")
    op.execute("DROP TABLE queries")
    op.execute("DROP TABLE chunks")
    op.execute("DROP TABLE documents")
    # The vector extension stays: other objects may use it.
