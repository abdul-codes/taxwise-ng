# Phase 0 spike results

Local measurements were taken on a Linux dev machine (Python 3.12, uv, Docker Postgres
`pgvector/pgvector:pg17`). Vercel CPU will be slower, so local numbers only bound the
deployed ones from below. Anything marked "needs deployment" has not been verified.

| Gate | Pass condition | Local result | Status |
|---|---|---|---|
| G1 Bundle | Under 500 MB | Runtime packages (clean venv, `uv sync --no-dev`): 244 MB. Model: 65 MB. Total about **309 MB** before Vercel's added bytecode. Largest: onnxruntime 63, numpy 30 + numpy.libs 27, sqlalchemy 18, openai 16, pillow.libs 15, tokenizers 12, psycopg_binary.libs 11. | Local estimate passes. Needs deployment (`VERCEL_ANALYZE_BUILD_OUTPUT=1`) for the real figure. |
| G2 Model | Loads offline from the bundle with no network | Loaded and embedded inside a network-less namespace (`unshare -rn`, DNS failed) with `HF_HUB_OFFLINE=1`. Loaded via `specific_model_path`, `local_files_only=True`. | Passes locally. Needs deployment to confirm the file is included in the function. |
| G3 Cold start | First embed under 10 s | Via uvicorn, first `/api/spike/embed`: load 3163 ms (import onnxruntime + load model), embed 49.7 ms. Warm: load 0 ms, embed 44.5 ms. Direct script: import+load 2.75 s, embed 27 ms. | Passes locally. Needs deployment (slower CPU, plus function cold start). |
| G4 Streaming | SSE events arrive over time | Local curl shows 5 `tick` events about 0.5 s apart (12:34:32.19, .69, 33.20, .70, 34.20, then `done` at 34.70). Deployed behaviour depends on Vercel buffering. | Passes locally. Needs deployment. |
| G5 Routing | `/api/*` reach FastAPI with the path intact, SPA routes work, `_routes` makes no extra functions | Locally `/api/health` and `/api/spike/*` resolve. Rewrites and function listing are Vercel behaviour. | Needs deployment. |
| G6 Database | Query succeeds through the pooled string with `prepare_threshold=None` | Against a plain Postgres 17 container (no PgBouncer): `/api/spike/db` ran one statement 7 times and found 0 rows in `pg_prepared_statements`. | Setting verified locally. Needs deployment against Neon's pooled endpoint. |
| G7 Model API | `deepseek-flash` responds with thinking disabled and streams | Not run: no API key here. | Run `DEEPSEEK_API_KEY=... uv run python scripts/spike_deepseek.py` and record time to first token. |

## Notes

- `vercel.json` is exactly the plan's version. It is untested on Vercel.
- `scripts/fetch_model.sh` fetches five files from Hugging Face at a pinned revision into
  `models/bge-small-en-v1.5/` with curl only. It took about 19 s locally.
- Remaining output to record after deployment: bundle size from the build analysis, cold and
  warm `/api/spike/embed` timings, whether `/api/spike/stream` events arrive spaced out, the
  function list (should show only `api/index`), and the G6/G7 results.
