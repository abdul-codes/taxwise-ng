# TaxWise NG: Architecture and Phased Development Plan

**Status:** Draft for review. No application code exists yet.
**Prepared:** 2026-11-06

TaxWise NG answers Nigerian tax questions for freelancers and small businesses, citing the exact section of the law for every answer. It also has a personal income tax calculator. It is a portfolio project, so code quality, tests and the README count as much as features.

The stack, data model and phases follow your brief. This plan checks the brief against current reality, and it differs from the brief in a few places. Each difference is listed in section 1 for your decision.

**Contents**

1. [Decisions needed before Phase 0](#1-decisions-needed-before-phase-0)
2. [What was checked](#2-what-was-checked)
3. [System architecture](#3-system-architecture)
4. [Repository layout](#4-repository-layout)
5. [Data model and migration](#5-data-model-and-migration)
6. [Cross-cutting conventions](#6-cross-cutting-conventions)
7. [Phase overview](#7-phase-overview)
8. [Phase 0: Foundations and deployment spike](#phase-0-foundations-and-deployment-spike)
9. [Phase 1: Ingestion](#phase-1-ingestion)
10. [Phase 2: Retrieval and Ask API](#phase-2-retrieval-and-ask-api)
11. [Phase 3: Calculator](#phase-3-calculator)
12. [Phase 4: Frontend](#phase-4-frontend)
13. [Phase 5: Evals, quality, deploy](#phase-5-evals-quality-deploy)
14. [Risk register](#14-risk-register)
15. [Libraries needing your approval](#15-libraries-needing-your-approval)
16. [Sources](#16-sources)

---

## 1. Decisions needed before Phase 0

D1 is decided. D2 blocks Phase 1, and the library list in section 15 blocks Phase 0. The rest have a recommendation that I will follow unless you say otherwise.

| # | Topic | Brief says | Problem | Recommendation |
|---|---|---|---|---|
| **D1** | LLM model | `deepseek-chat` | DeepSeek announced this name's retirement for 2026-07-24. Its current docs list `deepseek-flash` and `deepseek-v4-pro`. Thinking mode is now on by default. **Decided 2026-11-06:** use `deepseek-flash` with thinking disabled, set by a `DEEPSEEK_MODEL` env var. The provider and SDK stay as you specified. |
| **D2** | Which legal text | "Official text only" | The National Assembly's certified copies and the gazetted versions differ, mainly in the Tax Administration Act and the two establishment Acts. The revenue service says it enforces the gazetted laws, and a re-gazetting is reported but undated. | You choose the PDFs. Use the latest official gazette if you can get it, otherwise the certified copies. Record the version on each document and show it on the Sources page. |
| **D3** | Chunk size | 200–600 tokens | The embedding model truncates at 512 tokens, so the tail of a larger chunk is never embedded. | Hard cap of 500 model tokens including the header. Target 200–480. Short sections stay whole, below 200 if needed, because one chunk must never span two sections. |
| **D4** | Hierarchy | Act > Part > Chapter > Section | The one Act probed has Chapters containing Parts, and Part numbers restart in each Chapter. | Keep the `part` and `chapter` columns, but treat them as labels. Sections are the only key. |
| **D5** | Schema | Columns as listed | Three gaps: nothing identifies a section stably, pieces of a section can't be ordered, and the document's text version isn't recorded. | Add `chunks.section_key`, `chunks.chunk_index` and `documents.source_version`, make `documents.short_name` unique, and make `section_title` nullable. See section 5. |
| **D6** | Env vars | Pooled `DATABASE_URL` only | Migrations and bulk ingest should not go through the transaction-mode pooler. | Add `DIRECT_DATABASE_URL` for Alembic and ingest. The API keeps the pooled string. |
| **D7** | Model file on Vercel | Not specified | fastembed downloads the model on first use. That took about 20 s here, and it would repeat on cold starts in a read-only bundle. | Fetch the model at build time, ship it in the function, and load it offline. Download to `/tmp` is the fallback. |
| **D8** | LLM wire format | JSON response | Streaming tokens from inside a JSON document needs an incremental parser. DeepSeek's JSON mode can also return blank content when its output isn't valid JSON. | The model writes the answer as plain text, then a sentinel line, then the citations as JSON. The API response keeps your `{answer, citations, confidence}` shape. |
| **D9** | SSE events | `token`, `citations`, `done` | The client has no way to get the confidence, and nothing reports a failure after streaming has begun. | Put `confidence` in the `citations` payload and add an `error` event. |
| **D10** | Bundle limit | 250 MB | Vercel's Python limit is now 500 MB. The measured bundle is about 311 MB, which would fail the 250 MB target. | Use 500 MB as the hard limit and report the real size in the README. |

---

## 2. What was checked

The first table holds results I measured here, in a throwaway Python 3.12 environment. The second holds what vendors' docs say.

### Measured

| Check | Result | Effect on the plan |
|---|---|---|
| Runtime dependencies, installed size | 246 MB, of which onnxruntime 63, numpy 57, sqlalchemy 18, pillow 21, openai 16 | Plus the model, about **311 MB** before Vercel's added bytecode. |
| fastembed model on disk | 65 MB (the quantized ONNX build, not the full model) | Fine for bundling. |
| Import, offline load, first embed | 1.65 s, 0.35 s, 9 ms | Cold starts stay small if the model is bundled. CPU on Vercel will be slower. |
| Peak memory with model loaded | 282 MB | Well under the 2 GB function default. |
| 600-word input | Silently truncated to 512 tokens | The reason for D3. |
| `query_embed()` in fastembed 0.9.1 | Adds no prefix | The code must add the brief's query prefix itself, in one tested function. |

I also ran pypdf over one real copy, the Nigeria Tax Administration Act "Approved Copy to Print" (93 pages). The **Nigeria Tax Act itself has not been probed**, and neither have the other two Acts.

| Finding | Effect on the chunker |
|---|---|
| Text extracted from all 93 pages in 9.5 s, no empty pages | pypdf is viable for this copy. Scanned copies would not be, so Phase 1 warns on them. |
| Section titles are missing from the body text. "Pay As You Earn" appears only in the Arrangement of Sections on page 3. | Titles must be parsed from the Arrangement pages and joined by section number. |
| Arrangement pages put numbers and titles in separate blocks for the first entries | The parser must align two lists and check the counts match. |
| Section starts vary: `14.—(1)`, `15. . Notwithstanding`, `10.Suspension` | A single regex is not enough. |
| A simple regex found 167 candidates, 146 distinct, highest 148 | False positives and gaps exist. Sections must be accepted only in ascending sequence, and gaps must be reported. |
| Running headers alternate their order: `A 272 2025 No . 5 Nigeria Tax…` and the reverse | Strip both forms before parsing. |
| 36 line-break hyphens, 488 double spaces | Normalise at ingest, or quotes won't match. |
| Printed page labels (A 272) differ from PDF page numbers | `page_start` and `page_end` store the PDF page. |

### From vendor docs

| Topic | Finding |
|---|---|
| Vercel Python | Python 3.12 is the default. Limit is 500 MB uncompressed. Response streaming is supported, and the FastAPI guide lists SSE. |
| Vercel limits | Hobby: 2 GB memory, 300 s maximum duration. Your 60 s `maxDuration` fits. |
| Vercel `/api` directory | Docs now describe it as the path for existing projects, and each `.py` file in `/api` becomes its own function. New Python-plus-frontend projects are pointed at Services, which is in beta. |
| Bundling | No tree-shaking for Python. Everything reachable is included, so `requirements` must list runtime packages only. |
| DeepSeek thinking | On by default. Disable with `extra_body={"thinking": {"type": "disabled"}}`. |

### Other issues found while designing

| Issue | Resolution |
|---|---|
| `plainto_tsquery` ANDs all terms, so a full-sentence question matches almost nothing. On a test row about rent deductions, "can I deduct my rent in Lagos?" got 0 hits with AND and 1 with OR. | Rewrite to OR semantics (Phase 2). |
| Neon's pooled endpoint runs PgBouncer in transaction mode, which breaks psycopg 3's automatic prepared statements | Set `prepare_threshold=None` and use `NullPool`. |
| Re-ingest replaces chunks, so chunk IDs change and Sources links would break | Links use `section_key`, which survives re-ingest. |
| Text is streamed before citations are validated | The UI shows "Checking citations" until the `citations` event arrives. |
| The current shadcn CLI targets React 19 and removed `forwardRef` | Pin an older CLI with Tailwind v3 (Phase 4). |
| "NHIS" has been succeeded by the NHIA in Nigerian law | Keep your field name in the API, and label it after checking the Act's wording. |

---

## 3. System architecture

```mermaid
flowchart LR
  subgraph Local["Local only"]
    PDF["data/sources PDFs"] --> ING["ingest CLI"]
    EV["evals/run_evals.py"]
  end

  subgraph Vercel
    WEB["Vite static build"]
    subgraph FN["Python function: api/index.py"]
      API["FastAPI routers"]
      CORE["core: retrieval, llm, tax"]
      EMB["fastembed + bundled model"]
    end
  end

  USER["Browser"] --> WEB
  USER -->|"/api/*"| API
  API --> CORE
  CORE --> EMB
  CORE -->|"pooled, psycopg 3"| DB[("Neon Postgres + pgvector")]
  CORE -->|"OpenAI SDK"| DS["DeepSeek API"]
  ING -->|"direct connection"| DB
  EV --> CORE
```

**Boundaries**

- `core` holds all logic and imports nothing from `api`, `ingest` or `evals`.
- `api` handles HTTP only: parsing, status codes and SSE framing.
- `core/tax` has no I/O, no database and no LLM, so it is pure and table-testable.
- The `LLMProvider` protocol is the only code that knows about DeepSeek. Tests use a `FakeProvider`.

### Ask request flow

```mermaid
sequenceDiagram
  participant B as Browser
  participant A as FastAPI
  participant N as Neon
  participant D as DeepSeek

  B->>A: POST /api/ask {question}
  A->>N: Atomic rate-limit increment
  alt Over limit
    A-->>B: 429 and Retry-After
  else Allowed
    A->>A: Embed prefixed question
    A->>N: Vector top 20, full-text top 20
    A->>A: RRF merge, keep 8
    A->>D: Stream completion
    loop Until sentinel
      D-->>A: Delta
      A-->>B: event: token
    end
    D-->>A: Citations JSON
    A->>A: Validate quotes, adjust confidence
    A-->>B: event: token (disclaimer)
    A-->>B: event: citations
    A->>N: Insert queries row
    A-->>B: event: done {query_id}
  end
```

The log row is written before `done` for two reasons: `done` needs the query ID, and work after a response finishes may not be completed on serverless.

### Key design choices

| Choice | Reason |
|---|---|
| Synchronous SQLAlchemy and `def` endpoints | Embedding is CPU work anyway. FastAPI runs these in a threadpool, and `StreamingResponse` iterates sync generators. Two code paths for little gain are avoided. |
| Lazy, locked, per-process model singleton | Loaded once as you require, but `/calculate` and `/sources` don't pay for it. The lock matters because Fluid compute runs concurrent requests in one instance. |
| RRF in Python, not SQL | A pure function is simple to unit test. |
| One flow for both modes | `?stream=false` consumes the same generator and collects the result, so the two modes can't drift apart. |
| Disclaimer appended by the server | It is guaranteed, and it never goes through the LLM. |

---

## 4. Repository layout

```text
taxwise-ng/
├── api/
│   ├── index.py              # Exposes `app`; the only .py directly in api/
│   └── _routes/              # Underscore keeps these from becoming functions (verify in Phase 0)
│       ├── ask.py
│       ├── calculate.py
│       ├── sources.py
│       └── deps.py           # Client IP, DB session
├── core/
│   ├── config.py             # Pydantic settings
│   ├── db/
│   │   ├── engine.py         # NullPool engine, prepare_threshold=None
│   │   └── models.py
│   ├── embeddings.py         # Singleton; the only place the query prefix exists
│   ├── text.py               # normalise(), shared by ingest and citation validation
│   ├── retrieval/
│   │   ├── search.py         # Vector and full-text queries
│   │   └── fusion.py         # Pure RRF
│   ├── llm/
│   │   ├── provider.py       # LLMProvider protocol
│   │   ├── deepseek.py
│   │   └── prompt.py
│   ├── ask/
│   │   ├── service.py        # Orchestrates one question, yields events
│   │   ├── stream_parser.py  # Splits answer text from citation JSON
│   │   └── citations.py      # Validation and confidence rules
│   ├── ratelimit.py
│   └── tax/
│       ├── rules.py          # Loads and validates the YAML
│       └── calculator.py
├── ingest/
│   ├── __main__.py
│   ├── manifest.yaml         # File -> act name, year, effective date, version
│   ├── extract.py            # pypdf, per page
│   ├── clean.py              # Headers, hyphens, whitespace
│   ├── arrangement.py        # Section number -> title
│   ├── structure.py          # Chapter, Part, Section, Schedule detection
│   ├── chunk.py              # Token-bounded splitting
│   └── store.py              # Atomic replace per document
├── tax_rules/2026.yaml
├── evals/
│   ├── questions.yaml
│   ├── run_evals.py
│   └── results.md
├── migrations/               # Alembic
│   └── versions/0001_initial.py
├── scripts/fetch_model.sh    # Build-time model download
├── tests/                    # unit/, integration/, fixtures/
├── web/
│   └── src/
│       ├── pages/            # Ask, Calculator, Sources, SectionDetail, About
│       ├── components/       # ui/ holds shadcn; feature components beside it
│       ├── hooks/useAskStream.ts
│       └── lib/              # api.ts, parseSse.ts, schemas.ts
├── data/sources/             # Gitignored; you add PDFs
├── docs/ARCHITECTURE_PLAN.md
├── alembic.ini
├── pyproject.toml
├── uv.lock
├── vercel.json
├── .env.example
├── README.md
└── .github/workflows/ci.yml
```

The brief doesn't say where migrations live, so `migrations/` sits at the root, excluded from the bundle.

---

## 5. Data model and migration

### Schema

```mermaid
erDiagram
  documents ||--o{ chunks : contains
  documents {
    int id PK
    text act_name
    text short_name UK "added unique"
    text source_file
    int year
    date effective_date
    text source_version "added"
  }
  chunks {
    int id PK
    int document_id FK
    int chunk_index "added"
    text section_key "added"
    text part
    text chapter
    text section_number
    text section_title "nullable"
    int page_start
    int page_end
    text content
    tsvector tsv "generated"
    vector embedding "384 dims"
  }
  queries {
    bigint id PK
    timestamptz created_at
    text question
    int_array retrieved_chunk_ids
    text answer
    jsonb citations
    text confidence
    int latency_ms
    text ip_hash
  }
  rate_limits {
    text ip_hash PK
    timestamptz window_start PK
    int count
  }
```

### The added columns

- **`section_key`** is a stable slug such as `nta-2025-s30` or `nta-2025-sch4`. It is the `{id}` in `GET /api/sections/{id}`, and it is returned on every citation so the UI can link to it.
- **`chunk_index`** orders the pieces of a document, so a section can be rebuilt for display.
- **`section_number`** stays text, because schedules need values like `Fourth Schedule`.
- **`source_version`** records which text was ingested, for example `Gazette No. 117, 2025`. This is the D2 outcome.

`queries.retrieved_chunk_ids` will point at old IDs after a re-ingest. That's acceptable for a log, and `citations` keeps the readable reference. There is no foreign key on the array.

### Alembic migration `0001_initial.py`

Written as raw SQL because autogenerate can't express generated `tsvector` columns or HNSW indexes well. It is also easier to review.

This exact migration was run on a throwaway `pgvector/pgvector:pg17` container, upgrade and downgrade, with sample rows. The OR search, vector search and rate-limit SQL from Phase 2 ran there too. It has not been run on Neon yet.

```python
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
```

CI runs `alembic upgrade head` followed by `alembic check`, with an `include_object` filter for the generated column and indexes, so models and migration can't drift.

---

## 6. Cross-cutting conventions

**Python.** `pyproject.toml` with `uv`. Runtime packages go in `[project.dependencies]`. Ingest, migration and dev packages go in dependency groups, which keeps them out of the bundle. ruff and mypy strict. All functions are typed.

**Configuration.** `core/config.py` uses Pydantic settings and fails at startup if a required value is missing. The `postgresql://` URL is rewritten to `postgresql+psycopg://` in one place.

```text
DATABASE_URL=            # Neon pooled, sslmode=require
DIRECT_DATABASE_URL=     # Neon direct; migrations and ingest only
DEEPSEEK_API_KEY=
DEEPSEEK_MODEL=deepseek-flash
IP_HASH_SALT=
VITE_API_URL=/api
```

**Errors.** Domain exceptions in `core`, one handler in `api/index.py`, and a consistent `{"detail": "..."}` body. Before streaming starts, errors use HTTP status codes. After that, they use the SSE `error` event.

**Privacy and security**

- IPs are stored only as HMAC-SHA256 with `IP_HASH_SALT`.
- Questions are logged and sent to DeepSeek, so the Ask page and About page tell users not to include personal details.
- The question is delimited in the prompt as untrusted input. The LLM has no tools, and its output is rendered as text, never as HTML.
- `question` is limited to 3–500 characters, and only `/ask` is rate limited.

**Testing**

| Layer | Tool | Scope |
|---|---|---|
| Pure units | pytest | Chunker, RRF, stream parser, citations, calculator, normaliser |
| Integration | pytest + pgvector container | Retrieval SQL, rate limiter, ingest replace, API with `FakeProvider` |
| Evaluation | `run_evals.py`, not in CI | Real model and real data |
| Frontend | vitest + Testing Library | SSE parser, `useAskStream`, forms, page states |

CI never calls DeepSeek.

**Git.** One commit series per phase. As you've asked before, commits carry no Claude attribution.

---

## 7. Phase overview

Each phase ends with a short summary and test steps, then stops for your review.

| Phase | Goal | Size | Depends on | Ends when |
|---|---|---|---|---|
| **0** | Scaffold, migration, deployment spike | S | Library approval | Hello-world proves the model loads and SSE streams on Vercel |
| **1** | PDF to searchable chunks | L | 0, D2, your PDFs | `python -m ingest` is clean and idempotent on all sources |
| **2** | Hybrid retrieval and cited answers | L | 1 | `/api/ask` streams validated citations |
| **3** | Tax calculator | S | 0 | Every band boundary passes, and bands are verified against the Act |
| **4** | Web app | L | 2, 3 | All four pages work on mobile and by keyboard |
| **5** | Evals, CI, production deploy, README | M | 4 | Live demo, with published eval results |

Phase 3 could run before or alongside Phase 2, since it needs nothing from Phases 1–2 apart from checking the bands against the Act.

---

## Phase 0: Foundations and deployment spike

**Goal:** prove the risky deployment assumptions on a real Vercel deployment before building on them.

The brief asks to see the folder structure, schema and migration first. Those are sections 4 and 5 above, for your approval.

**Tasks**

1. `git init`, `.gitignore`, `pyproject.toml`, `.python-version`, `.env.example`.
2. Add `core/config.py`, `core/db/engine.py`, `core/db/models.py`, and Alembic with `0001_initial`.
3. Create a Neon project and run the migration through `DIRECT_DATABASE_URL`. Choose the Vercel function region to match Neon's.
4. Build the smallest spike app with `/api/health`, `/api/spike/embed` and `/api/spike/stream`, plus a stub Vite page.
5. Deploy with this `vercel.json`, expected to need adjustment. **Result:** this version failed G5, and the project now uses Vercel Services. See `docs/spike-results.md` and the current `vercel.json`.

```json
{
  "buildCommand": "sh scripts/fetch_model.sh && npm --prefix web ci && npm --prefix web run build",
  "outputDirectory": "web/dist",
  "functions": {
    "api/index.py": {
      "maxDuration": 60,
      "includeFiles": "{core/**,tax_rules/**,models/**}",
      "excludeFiles": "{web/**,ingest/**,evals/**,data/**,tests/**,migrations/**}"
    }
  },
  "rewrites": [
    { "source": "/api/(.*)", "destination": "/api/index" },
    { "source": "/((?!api/).*)", "destination": "/index.html" }
  ]
}
```

**Gates.** Each one is checked on the deployment, with `VERCEL_ANALYZE_BUILD_OUTPUT=1` set.

| Gate | Pass condition | If it fails |
|---|---|---|
| G1 Bundle | Under 500 MB | Remove unneeded packages, then consider Large Functions (beta) |
| G2 Model | Loads offline from the bundle with no network | Download to `/tmp` on cold start |
| G3 Cold start | First embed under 10 s | Review the CPU tier and lazy imports |
| G4 Streaming | Curl shows SSE events arriving over time, not all at once | `?stream=false` in the UI, as your brief allows, noted in the README |
| G5 Routing | `/api/*` reach FastAPI with the path intact, SPA routes work, and `_routes` makes no extra functions | Move to Vercel Services (beta), or move routers under `core` |
| G6 Database | A query succeeds through the pooled string with `prepare_threshold=None` | Fix the connection settings |
| G7 Model API | `deepseek-flash` responds with thinking disabled and streams | Revisit D1 |

**Test it:** `alembic upgrade head`, then curl the three spike endpoints on the deployed URL.

**Deliverable:** a `docs/spike-results.md` with measured numbers. Spike endpoints are removed before Phase 1 ends.

---

## Phase 1: Ingestion

**Goal:** `python -m ingest ./data/sources` turns the Acts into correct, section-accurate chunks in Neon.

```mermaid
flowchart LR
  A["manifest + PDF"] --> B["extract pages"]
  B --> C["clean"]
  C --> D["parse Arrangement"]
  C --> E["detect structure"]
  D --> F["sections with titles"]
  E --> F
  F --> G["chunk to token limit"]
  G --> H["embed in batches"]
  H --> I["atomic replace"]
```

### Module design

| Module | Responsibility |
|---|---|
| `manifest.yaml` | Metadata that can't come from a filename. A PDF with no entry is an error. |
| `extract.py` | Text per page with pypdf. Warns on pages under 30 characters. |
| `clean.py` | Strips running headers in both orders, joins hyphenated line breaks, collapses whitespace. Keeps a map to PDF pages. |
| `arrangement.py` | Finds the Arrangement of Sections, and pairs numbers with titles. Handles the split-block layout and checks counts. |
| `structure.py` | Walks the body and tracks current Chapter, Part and Schedule. Accepts a section start only when it is the expected next number, which rejects false positives. |
| `chunk.py` | Splits sections into chunks using the model's own tokenizer. |
| `store.py` | Upserts the document on `short_name`, then deletes and inserts its chunks in one transaction. |

### Chunking rules

1. A section under the limit is one chunk.
2. A longer section splits at subsection boundaries `(1)`, `(2)`, then at paragraphs `(a)`, `(b)`.
3. A single oversized subsection splits on sentences.
4. Every piece starts with a header, for example `Nigeria Tax Act 2025, Section 30: Eligible deductions`.
5. Header plus body stays within 500 tokens.
6. No chunk spans two sections.
7. Schedules are parsed as their own units. Tables in schedules need a manual check, because the tax bands live in one.

The token count comes from the tokenizer inside fastembed, which is not a public API. fastembed is pinned, and a test covers this.

**Guidance notes** have no section numbering, so they use a simpler heading and paragraph chunker, with headings as `section_number`.

### CLI output

```text
$ python -m ingest ./data/sources
nta-2025    pages 200  empty 0  sections 202/202  schedules 14  chunks 610
ntaa-2025   pages  93  empty 0  sections 148/148  schedules  3  chunks 301
...
TOTAL docs 4  chunks 1,180  empty pages 0  sequence gaps 0
```

(Figures are illustrative.)

`--dry-run` writes chunks to JSONL with no database or embeddings, for checking by eye. Sequence gaps exit non-zero unless `--allow-gaps` is passed.

### Tests

- Chunker on a small fixture Act: nesting, restarted Part numbers, all observed section-start formats, and a false positive such as a numbered list inside a section.
- Header on every piece, token cap respected, no chunk across sections.
- Arrangement parsing, including split blocks.
- Integration: running ingest twice gives the same row count, with `section_key` values unchanged.

**Exit criteria**

- All Acts ingested with zero sequence gaps, or each gap explained.
- A manual review of 20 random chunks finds the right section and title.
- The Fourth Schedule table is readable in its chunk.

---

## Phase 2: Retrieval and Ask API

**Goal:** a question returns a short, cited answer, and any citation that can't be proven is removed.

### Retrieval

```sql
-- Vector, top 20
SELECT id FROM chunks ORDER BY embedding <=> :query_vec LIMIT 20;

-- Full text, top 20, OR semantics
WITH q AS (
  SELECT to_tsquery('english',
           replace(plainto_tsquery('english', :question)::text, ' & ', ' | ')) AS query
)
SELECT c.id
FROM chunks c, q
WHERE c.tsv @@ q.query
ORDER BY ts_rank_cd(c.tsv, q.query, 32) DESC
LIMIT 20;
```

Fusion: `score(chunk) = Σ 1 / (60 + rank)` across both lists, with chunk ID as the tie-break. Keep the top 8.

The query text gets the prefix from your brief. Passages get no prefix. This logic exists only in `core/embeddings.py`, and a test pins it.

If `plainto_tsquery` gives an empty query, because the question is all stop words, the search uses vector results alone.

### LLM output

The system prompt carries your rules. The model is told to reply in this form:

```text
Rent paid can reduce your chargeable income, up to a limit...
<<<CITATIONS>>>
{"citations":[{"act":"Nigeria Tax Act 2025","section":"30","quote":"..."}],"confidence":"high"}
```

`stream_parser.py` passes text through as tokens, holding back any partial match of the sentinel, then parses what follows it. If that JSON is missing or invalid, the result is no citations and `low` confidence, and the answer is not lost. Settings: `max_tokens` 900, low temperature, 45 s timeout, thinking disabled.

### Citation validation

A citation survives only if all of these are true:

1. Its act resolves to a document, using a name and short-name alias map.
2. Its section resolves after normalising, so `Section 30(2)(a)` matches `30`.
3. Its normalised quote is a substring of a **retrieved** chunk of that document and section.
4. The quote has at least 5 words, which stops trivial matches. A quote that holds a figure needs only 3 (added 2026-11-12: the Fourth Schedule's band lines, such as "Next N2,200,000 at 15%", are 3 to 4 words).

`core/text.py::normalise` applies Unicode NFKC, unifies quotes and dashes, collapses whitespace and casefolds. Your brief specifies whitespace normalisation. The rest absorb the typographic differences an LLM introduces.

| Situation | Confidence |
|---|---|
| All citations valid | As the model stated |
| Some dropped | One level lower |
| An answer with none valid | `low` |

### API

| Endpoint | Behaviour |
|---|---|
| `POST /api/ask` | SSE by default. Headers: `text/event-stream`, `Cache-Control: no-cache, no-transform`, `X-Accel-Buffering: no`. |
| `POST /api/ask?stream=false` | `{answer, citations, confidence, query_id}` |
| `GET /api/health` | Liveness |

```text
event: token
data: {"text":"Rent paid can"}

event: citations
data: {"citations":[{"act":"...","section":"30","quote":"...","section_key":"nta-2025-s30"}],"confidence":"high"}

event: done
data: {"query_id":123}
```

Every answer ends with "General information, not professional tax advice."

### Rate limiting

One atomic statement, so concurrent requests can't race past the limit:

```sql
INSERT INTO rate_limits (ip_hash, window_start, count)
VALUES (:ip_hash, date_trunc('hour', now()), 1)
ON CONFLICT (ip_hash, window_start)
DO UPDATE SET count = rate_limits.count + 1
RETURNING count;
```

Over 20 returns a 429, a friendly message and `Retry-After`. This runs before embedding, so abuse costs little. Old rows are deleted occasionally on a random sample of requests. The IP is taken from `x-forwarded-for`, set by Vercel.

### Tests

- RRF: known ranks, overlap, one empty list.
- Stream parser: sentinel split across deltas, no sentinel, invalid JSON, sentinel at the very end.
- Citations: each rule above, each confidence transition, a fabricated quote, a real quote cited to the wrong section.
- Integration with `FakeProvider`: event order, log row written, disclaimer present, 429 on request 21, and matching content for stream and non-stream.

**Exit criteria:** curl shows live tokens, answers cite real sections, an off-topic question gets a "not covered" reply, and a planted bad citation is dropped.

---

## Phase 3: Calculator

**Goal:** an exact, explainable tax computation with no LLM.

### Rules file

```yaml
# tax_rules/2026.yaml
# TODO(verify): every value below must be checked against the Act before release.
verified: false
tax_year: 2026
bands:                                # TODO(verify): Fourth Schedule, via s.58
  - { width: 800000, rate: "0.00" }
  - { width: 2200000, rate: "0.15" }
  - { width: 9000000, rate: "0.18" }
  - { width: 13000000, rate: "0.21" }
  - { width: 25000000, rate: "0.23" }
  - { width: null, rate: "0.25" }     # Above 50,000,000
rent_relief:                          # TODO(verify): s.30(2)(a)(vi)
  rate: "0.20"
  cap: 500000
```

Your draft bands match the secondary sources I saw, except one BusinessDay table that looks incomplete. The rent relief rule and both section references come from secondary sources only, so they are marked for checking too. Phase 1 gives us the Act's text to check against. Also to check: any exemption for minimum-wage earners, and the conditions on each deduction.

### Computation

1. Convert to NGN if needed: `amount × user_rate`.
2. Compute rent relief as `min(rent × 20%, 500,000)`.
3. Taxable income is income minus pension, NHF, NHIS, rent relief and other deductions, floored at zero.
4. Walk the bands, recording the amount and tax for each.
5. Effective rate is tax ÷ gross income, and the monthly figure is tax ÷ 12.

All money uses `Decimal`, never float, and rounds to kobo at the end. The rules are loaded once and validated by a Pydantic model, which checks that only the last band is unbounded.

`POST /api/calculate` returns the breakdown plus `rules_verified`. While that is false, the UI shows a "rates not yet verified" notice.

### Table-driven tests

Hand-computed from your draft bands, with no deductions:

| Taxable income | Total tax |
|---|---:|
| 0 | 0 |
| 800,000 | 0 |
| 800,001 | 0.15 |
| 3,000,000 | 330,000 |
| 12,000,000 | 1,950,000 |
| 25,000,000 | 4,680,000 |
| 50,000,000 | 10,430,000 |
| 60,000,000 | 12,930,000 |

Also covered: one naira either side of every boundary, rent relief below and above the cap, deductions above income, USD conversion, a USD input with no rate, and negative inputs rejected.

**Exit criteria:** all tests pass, and every TODO is cleared against the Act with its section recorded, which sets `verified: true`.

---

## Phase 4: Frontend

**Goal:** a calm, fast, accessible black-and-white app.

### Setup

- React 18, Vite, TypeScript strict, React Router, TanStack Query.
- Tailwind v3 and shadcn/ui with the neutral theme. Newer CLI releases target React 19 and drop `forwardRef`, so a pre-React-19 release is pinned. I recall that as `shadcn@2.3.0`, which I couldn't confirm, so the exact version gets checked at setup.
- Vite proxies `/api` to the local server in development. Base URL from `VITE_API_URL`, default `/api`.

### Pages

| Route | Content | Data |
|---|---|---|
| `/` Ask | Chat layout, example chips, confidence badge, citations accordion | `useAskStream` |
| `/calculator` | Form, then a result table of each band | `useMutation` |
| `/sources` | Acts and their sections, searchable by the browser | `useQuery` |
| `/sources/:sectionKey` | Full section text, version and page numbers | `useQuery` |
| `/about` | How it works, privacy note, disclaimer | Static |

Two endpoints support Sources: `GET /api/sources` returns documents and their section lists, and `GET /api/sections/{section_key}` returns the section rebuilt in `chunk_index` order. A citation that links to a section also scrolls to and highlights the quoted text, if it is found.

### `useAskStream`

- `parseSse.ts` is a pure function handling events split across network chunks, so it can be tested alone.
- A reducer tracks `idle → streaming → checking → done | error`. `checking` starts when the answer text finishes and shows "Checking citations".
- `AbortController` cancels on unmount, or when a new question is asked.
- If streaming isn't usable or fails before the first token, it falls back to `?stream=false`.
- A 429 shows the friendly message.

### Forms

The shadcn Form uses react-hook-form with zod. The zod rules mirror the Pydantic ones. The rate field appears only for USD. Money inputs format with thousands separators but send plain numbers.

### Accessibility and design

- Mobile first, tested at 320 px.
- Black, white and greys only. Confidence uses a word plus fill style, never colour alone.
- Every input is labelled, and focus rings are visible.
- Full keyboard use, including chips and accordion.
- The answer region uses `aria-live="polite"` and announces when finished, not on each token.
- Respects `prefers-reduced-motion`.
- Each data view has loading skeleton, error with retry, and empty states.

### Tests

`parseSse` fragment cases, `useAskStream` with a mocked stream, the calculator form's validation and result, and the three data states on Sources.

**Exit criteria:** every page works at phone width and by keyboard alone, and an automated accessibility check is clean if you approve the tool for it.

---

## Phase 5: Evals, quality, deploy

**Goal:** publish evidence that it works, and ship it.

### Evals

`evals/questions.yaml` has 30 realistic questions, with expected act and sections checked by hand against the text, never taken from the model's answers.

```yaml
- id: rent-relief-01
  question: I rent my flat in Lagos. Can I deduct my rent?
  expected:
    - { act: nta-2025, sections: ["30"] }   # Confirm against the Act
  topic: individuals
```

Coverage: individuals, freelancers, small companies, VAT, filing, penalties, registration, and the revenue bodies.

`run_evals.py` writes `evals/results.md` with:

- **hit@8:** the share of questions where an expected section is in the retrieved set.
- **Citation validity:** valid citations over all citations the model produced.
- A per-question table, plus failed questions for review.

Proposed targets, to be reviewed after the first run: hit@8 at least 85%, validity at least 90%. Failures may lead to tuning chunk sizes or the title weight, and the before-and-after numbers make a good README section.

### CI

```text
python job:  ruff check → ruff format --check → mypy → pytest (service: pgvector/pgvector:pg17) → alembic check
web job:     eslint → tsc --noEmit → vitest run
```

### Production deploy

1. Run `alembic upgrade head` and ingest against production Neon.
2. Set env vars in Vercel, and check the region matches Neon.
3. Deploy and confirm bundle size in the build output.
4. Smoke test: ask, calculate, Sources link, 429 after 20 questions, and streaming on mobile data.

### README

Problem, demo link, screenshots, Mermaid architecture diagram, retrieval and citation validation explained, eval results, setup (Neon, keys, ingest, Vercel), limitations and disclaimer. Limitations should name the disputed text versions, which version is ingested, and that the law may change.

**Exit criteria:** live URL, green CI, published eval results, and a fresh clone can follow the README to a working app.

---

## 14. Risk register

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| Ingested text differs from what is enforced | Medium | High | D2, `source_version` shown to users, limitations in README |
| Nigeria Tax Act extracts worse than the Act probed, especially schedule tables | Medium | High | Probe at the start of Phase 1. If a table is unreadable, stop and agree an approach, since OCR is out of scope |
| A wrong band or section reference in the calculator | Medium | High | `verified` flag, UI notice, and a manual check against the Act |
| Model loading fails in the Vercel bundle | Medium | High | Gate G2, `/tmp` fallback |
| `api/` layout differs from Vercel's current defaults | Medium | Medium | Gate G5, Services fallback |
| DeepSeek renames models again (it has twice in 2026) | High | Low | Env var, provider interface, Gate G7 |
| Answer text is shown and its citations then fail | Medium | Medium | "Checking citations" state, and a warning shown if none survive |
| Questions contain personal data sent to a third party | Medium | Medium | Notice on Ask and About pages |
| Neon cold start slows the first request | High | Low | Streams begin only after retrieval, so the UI shows a "Searching the Acts" state |
| The law is amended | Medium | Medium | Re-ingest is one command, and a dated `tax_rules` file makes changes visible |

---

## 15. Libraries needing your approval

Your rules say to ask before adding anything unlisted. These are the ones I expect to need.

**Python runtime**

| Package | Why | Alternative |
|---|---|---|
| `pgvector` | SQLAlchemy `Vector` type | Hand-written type and casts |
| `pydantic-settings` | Env configuration | `os.environ` with manual checks |
| `PyYAML` | Reads `tax_rules/2026.yaml` | None practical |

`psycopg[binary]` is treated as your psycopg 3, since Vercel has no system libpq.

**Python, not deployed**

| Package | Why |
|---|---|
| `pypdf` | Listed in your brief, noted here because it's excluded from the bundle |
| `uv` | Dependency management, and Vercel supports it directly. It's a tool, not a library. |
| `pytest`, `pytest-cov`, `httpx` | Tests. FastAPI's `TestClient` needs httpx. |
| `ruff`, `mypy`, `types-PyYAML` | Your CI requirements |
| `uvicorn` | Local dev server |

**Web**

| Package | Why |
|---|---|
| `react-hook-form`, `@hookform/resolvers`, `zod` | shadcn Form, with zod from your brief |
| `clsx`, `tailwind-merge`, `class-variance-authority`, `lucide-react`, `tailwindcss-animate`, Radix packages | Installed by shadcn |
| `vitest`, `@testing-library/react`, `@testing-library/user-event`, `@testing-library/jest-dom`, `jsdom` | Tests |
| `eslint`, `typescript-eslint`, React plugins | Lint |
| `react-markdown` (optional) | Only if answers need formatting. Plain text is the default. |
| `vitest-axe` (optional) | Automated accessibility checks |

---

## 16. Sources

Blogs and news were used here only to identify risks. Nothing from them goes into the corpus, and legal facts in this plan stay unverified until checked against the Acts.

**Vendor documentation**

- [DeepSeek changelog](https://api-docs.deepseek.com/updates)
- [DeepSeek models and pricing](https://api-docs.deepseek.com/quick_start/pricing)
- [DeepSeek thinking mode](https://api-docs.deepseek.com/guides/thinking_mode)
- [DeepSeek JSON output](https://api-docs.deepseek.com/guides/json_mode)
- [Vercel Python runtime](https://vercel.com/docs/functions/runtimes/python)
- [Vercel Python in `/api`](https://vercel.com/docs/functions/runtimes/python/api-directory)
- [Vercel function limits](https://vercel.com/docs/functions/limitations)
- [Vercel Services](https://vercel.com/docs/services)
- [Ship a FastAPI app on Vercel](https://vercel.com/kb/guide/ship-a-fastapi-app-on-vercel)
- [shadcn/ui Tailwind v4 notes](https://ui.shadcn.com/docs/tailwind-v4)

**Legal text status (context only)**

- [KPMG: certified versions released](https://kpmg.com/us/en/taxnewsflash/news/2026/01/tnf-nigeria-certified-versions-of-tax-reform-legislation-released-by-national-assembly.html)
- [The Nigeria Lawyer: certified copies and re-gazetting](https://thenigerialawyer.com/national-assembly-ctcs-expose-post-passage-alteration-of-nigerias-tax-laws-as-government-re-gazettes-acts-without-naming-those-responsible/)
- [AllAfrica: certified true copies](https://allafrica.com/stories/202601050427.html)
- [Guardian: Oyedele on the gazetted laws](https://guardian.ng/business-services/gazetted-tax-laws-not-altered-says-oyedele/)
- [Nairametrics: gazette publication and effective dates](https://nairametrics.com/2025/09/09/fg-nigerias-new-tax-reform-laws-officially-published-in-gazette/)

**Tax rules (context only)**

- [Mondaq: PIT deductions under the Nigeria Tax Act](https://www.mondaq.com/nigeria/tax-authorities/1751764/comprehensive-guide-personal-income-tax-deductions-under-the-nigeria-tax-act-2025)
- [TheCable: rent relief](https://www.thecable.ng/new-tax-law-introduces-rent-relief-capped-at-n500k-for-nigerians)
