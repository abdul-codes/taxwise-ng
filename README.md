# TaxWise NG

Nigerian tax Q&A with section-level citations, plus a personal income tax calculator.

Ask a tax question in plain English. TaxWise retrieves the relevant sections of the 2025 tax laws, streams an answer, and cites the exact section and quoted text behind each point — so every claim can be checked against the Act.

> General information, not professional tax advice.

---

## Highlights

- **Grounded answers with citations** — streamed answers built from the ingested Acts. Every citation is checked against the stored section text before it is shown, with a confidence badge.
- **Hybrid retrieval** — pgvector cosine search + Postgres full-text search, fused with weighted Reciprocal Rank Fusion, plus a small glossary that maps everyday words to legal terms.
- **An eval harness, not vibes** — a 30-question tuning set and a held-out question set, scored on retrieval hit@8 and citation validity. Held-out hit@8 went from **58% → 86%** across the work.
- **Personal income tax calculator** — 2026 bands, rent relief, pension/NHF/NHIS deductions, NGN or USD, decimal-string money (no float rounding).
- **Source browser** — every ingested Act, its sections, metadata and version, and the full stored text.
- **Production-shaped API** — SSE streaming, per-IP rate limiting (20 questions/hour), graceful fallbacks, strict TypeScript and strict mypy.

---

## Eval results

**hit@8** = share of questions whose expected law section appears in the top 8 retrieved chunks (target 85%).
**Citation validity** = share of answers whose citations point to a real section and quote text that actually appears there (target 90%).

| Stage | Tuning hit@8 (30 Qs) | Held-out hit@8 | Citation validity |
| --- | --- | --- | --- |
| Baseline: equal-weight RRF, every query term ORed | 67% (20/30) | 58% (7/12) | not measured |
| After retrieval tuning (2026-11-12) | 93% (28/30) | 83% (10/12) | 97% |
| After loading the tax administration + revenue service Acts, +2 held-out Qs (2026-11-30) | 93% (28/30) | **86% (12/14)** | 95% tuning / **97% held-out** |

The held-out questions were written after tuning began and were never used to tune the system. Expected law sections were read from the Act text, not taken from model answers.

**What changed in `core/retrieval/`:**

1. **Dropped common terms from full-text search.** Postgres `ts_rank_cd` has no inverse document frequency, so words like "tax" and "pay" ranked long generic sections first. Terms that appear in more than 5% of chunks (and more than 10 chunks) are left out of the query.
2. **Weighted full text down to 0.5 in RRF.** Vector search already put the expected section in its top 10 for nearly every question; full text mostly added noise.
3. **Added a small glossary** for everyday words the Acts never use (e.g. crypto → digital/virtual assets, seize → distrain).

The tuning notes and known misses are in [`evals/README.md`](evals/README.md); per-question results are in [`evals/results.md`](evals/results.md) and [`evals/holdout-results.md`](evals/holdout-results.md).

---

## How it works

```mermaid
flowchart LR
  I["ingest CLI<br/>PDF → sections → chunks"] --> DB[("PostgreSQL<br/>documents · chunks · pgvector")]
  M["BAAI/bge-small-en-v1.5<br/>(local, ONNX)"] --> I
  U["React SPA"] -->|"POST /api/ask"| A["FastAPI"]
  A --> R["Hybrid retrieval<br/>pgvector + full text → weighted RRF"]
  R --> DB
  R -->|"top 8 chunks"| L["DeepSeek<br/>(streaming)"]
  A -->|"token / citations / done"| U
  L --> C["Citation validator<br/>quote must exist in section text"]
  C --> A
  A --> DB
```

1. **Ingest** — `ingest` parses the gazette PDFs into sections (with schedules), caps chunks at 500 tokens to fit the embedding model's limit, embeds them locally with `BAAI/bge-small-en-v1.5`, and stores them in Postgres with pgvector.
2. **Retrieve** — the question is embedded (with the model's query prefix); vector top 20 and full-text top 20 are fused with weighted RRF; a small glossary expands everyday terms before search.
3. **Answer** — the top 8 chunks and a strict prompt go to DeepSeek, which streams an answer. Citations are extracted, normalised and validated against the stored section text; the disclaimer is appended; confidence reflects citation coverage.
4. **Serve** — FastAPI exposes the API; the React SPA renders the stream, citations, source library and calculator. Answers are persisted with their citations for audit.

### Stack

| Layer | Technology |
| --- | --- |
| Backend | Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2 |
| Database | PostgreSQL + `pgvector` (Neon in the deployed setup) |
| Embeddings | `fastembed` + `BAAI/bge-small-en-v1.5` (ONNX, local, 384-dim) |
| Retrieval | pgvector cosine + Postgres full-text (`tsvector`) + weighted RRF |
| LLM | DeepSeek (`deepseek-flash`, streaming) via the OpenAI-compatible API |
| Frontend | React 18, TypeScript, Vite, Tailwind CSS, TanStack Query, Radix UI |
| Migrations | Alembic |
| Quality | pytest, Vitest, Ruff, mypy (strict) |
| Deployment | Vercel Services (Vite SPA + FastAPI function), `vercel.json` included |

---

## API overview

All routes are under `/api`. Full request/response shapes are in [`docs/api-contract.md`](docs/api-contract.md).

| Method | Route | Purpose |
| --- | --- | --- |
| `POST` | `/api/ask` | Ask a question. Default: `text/event-stream` (`token`, `citations`, `done`, `error`). `?stream=false` returns JSON. |
| `GET` | `/api/sources` | List ingested Acts and their sections. |
| `GET` | `/api/sections/{section_key}` | Full stored text and metadata for one section. |
| `POST` | `/api/calculate` | Personal income tax calculation for 2026. |
| `GET` | `/api/health` | `{"status": "ok"}` |

```bash
curl -N -X POST http://localhost:8000/api/ask \
  -H 'Content-Type: application/json' \
  -d '{"question":"I rent my flat in Lagos. Can I deduct my rent?"}'
```

- `question` must be 3–500 characters after trimming (422 otherwise).
- More than 20 questions per hour from one IP returns `429` with `Retry-After`.
- Citations look like `{"act": "Nigeria Tax Act 2025", "section": "30", "quote": "...", "section_key": "nta-2025-s30"}`.

---

## Getting started

### Prerequisites

- Python 3.12 and [uv](https://docs.astral.sh/uv/)
- Node.js 20+
- PostgreSQL 15+ with the `pgvector` extension
- A DeepSeek API key

### 1. Database

```bash
docker run -d --name taxwise-pg \
  -e POSTGRES_PASSWORD=postgres -e POSTGRES_DB=taxwise \
  -p 5432:5432 pgvector/pgvector:pg17
```

```bash
git clone https://github.com/abdul-codes/taxwise-ng.git
cd taxwise-ng
cp .env.example .env
```

Set `DATABASE_URL=postgresql://postgres:postgres@localhost:5432/taxwise` and `DIRECT_DATABASE_URL` to the same local URL, then fill in your `DEEPSEEK_API_KEY`.

### 2. Install, migrate, fetch the embedding model

```bash
uv sync
sh scripts/fetch_model.sh     # downloads the pinned BGE-small ONNX model into models/ (gitignored)
uv run alembic upgrade head
```

### 3. Load the Acts

The source PDFs are not committed to the repo. Put the copies named in [`ingest/manifest.yaml`](ingest/manifest.yaml) (the three 2025 Acts) into `data/sources/`, then:

```bash
uv run python -m ingest ./data/sources --dry-run chunks.jsonl   # parse and inspect chunks, no DB or embeddings
uv run python -m ingest ./data/sources                          # embed and store
```

### 4. Run the API and web app

```bash
# Terminal 1 — API on http://localhost:8000
uv run uvicorn api.index:app --reload --port 8000

# Terminal 2 — web app on http://localhost:5173 (Vite proxies /api to :8000)
cd web
npm install
npm run dev
```

### Environment variables

| Variable | Needed for | Purpose |
| --- | --- | --- |
| `DATABASE_URL` | API | Postgres connection string used by the API (pooled Neon or local). `postgres://` / `postgresql://` is converted to the psycopg driver automatically. |
| `DIRECT_DATABASE_URL` | Migrations, ingest | Direct (non-pooled) Postgres connection. |
| `DEEPSEEK_API_KEY` | `/api/ask` | DeepSeek API key. |
| `DEEPSEEK_MODEL` | optional | Default `deepseek-flash`. |
| `IP_HASH_SALT` | rate limiting | Salt used when hashing client IPs for the per-IP question limit. Set a random value. |
| `VITE_API_URL` | optional | Frontend API base; defaults to `/api`. |

---

## Tests and checks

```bash
uv run pytest tests/unit -q        # 361 unit tests — no database, model or network needed
uv run mypy                        # strict, 78 source files
uv run ruff check .

# Integration tests need a migrated Postgres with pgvector
TEST_DATABASE_URL=postgresql://postgres:postgres@localhost:5432/taxwise_test \
  uv run pytest tests/integration -q

cd web
npx vitest run                     # 58 frontend tests
npm run build                      # tsc --noEmit + vite build
```

---

## Evals

```bash
# Retrieval hit@8 only — no LLM calls
uv run --env-file .env python -m evals.run_evals

# Also ask the model and score citation validity
uv run --env-file .env python -m evals.run_evals --answers

# Held-out set
uv run --env-file .env python -m evals.run_evals \
  --questions evals/holdout.yaml --out evals/holdout-results.md
```

The harness needs the database populated. It writes a Markdown report with each question's expected section, first hit rank, valid citations and confidence.

---

## Deployment

`vercel.json` uses Vercel Services with two services:

| Service | Root | What it runs |
| --- | --- | --- |
| `web` | `web/` | Vite static build with SPA fallback |
| `api` | `.` | FastAPI (`api.index:app`); the embedding model is fetched at build time by `scripts/fetch_model.sh` and bundled into the function |

Set the same environment variables in the Vercel project (`DATABASE_URL` pointing at a pgvector-enabled Postgres such as Neon, `DEEPSEEK_API_KEY`, etc.) and run `uv run alembic upgrade head` against the production database before deploying. Deployment notes and spike measurements are in [`docs/spike-results.md`](docs/spike-results.md).

---

## Project structure

```
api/
  index.py          FastAPI app wiring
  _routes/          ask, calculate, sources, health, dependencies
core/
  ask/              ask pipeline, SSE stream parser, citation validation
  retrieval/        hybrid search, weighted RRF fusion, glossary
  llm/              DeepSeek provider, prompt builder
  tax/              PIT calculator and rule loading
  db/               SQLAlchemy models and engine
  config.py         settings (pydantic-settings)
ingest/             PDF parsing → sections → token-bounded chunks → embeddings
migrations/         Alembic migrations (pgvector schema)
tax_rules/          2026 PIT bands, reliefs and confirmation notes
evals/              question sets, eval runner, reports
tests/              unit tests (361) and Postgres integration tests
web/                React + TypeScript + Vite SPA
docs/               API contract, architecture plan, deployment spike results
scripts/            embedding model fetch, DeepSeek spike
```

---

## Data and limitations

- **Not all of the 2025 Acts are loaded.** The three Acts above are ingested. The Joint Revenue Board (Establishment) Act 2025 is not included because the only available copy is a scan with OCR errors that cannot be quoted reliably.
- **Known retrieval misses** are listed in [`evals/README.md`](evals/README.md) (e.g. the Fourth Schedule for a simple "how much tax will I pay" question, section 187 for VAT on medicines, and two held-out disposal questions).
- **Laws change.** Rules in `tax_rules/2026.yaml` are versioned and checked against specific Gazette text; re-verify before relying on them.
- **Answers are general information**, not professional tax advice.
