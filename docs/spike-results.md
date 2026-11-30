# Phase 0 spike results

Deployed results come from a Vercel preview (Hobby, region `cle1`) on 2026-11-11, with Neon
in AWS us-east-2 running Postgres 18.6. Requests went through `vercel curl`, because previews
are behind Deployment Protection. Local results come from a Linux dev machine with Python
3.12 and a `pgvector/pgvector:pg17` container.

| Gate | Pass condition | Deployed result | Status |
|---|---|---|---|
| G1 Bundle | Under 500 MB | Function is **154.6 MB**, including the 63.4 MB model. Vercel reported 292.6 MB of dependencies and installs part of them into `/tmp` at cold start ("Runtime dependencies installed in 2.34s"). | Pass |
| G2 Model | Loads offline from the bundle | `/api/spike/embed` returned dim 384. The model ships in the function (`models/bge-small-en-v1.5/model_optimized.onnx`). | Pass |
| G3 Cold start | First embed under 10 s | Cold: load 1859 ms, embed 21 ms, 2.7 s for the whole request. Warm: embed 17 ms. The first request to a fresh instance also pays the 2.3 s dependency install. | Pass |
| G4 Streaming | SSE events arrive over time | Events arrived at 06.58, 07.23, 07.59, 08.08, 08.61 and `done` at 09.08, about 0.5 s apart. Not buffered. | Pass |
| G5 Routing | `/api/*` reach FastAPI with the path intact, SPA routes work | Failed with the plan's `vercel.json`: the FastAPI preset took all traffic, and the `/api/(.*)` rewrite reached FastAPI as `/api/index`, so every route returned 404. Passes with Vercel Services (beta): `/api/health` 200, `/` and `/sources/x` serve the SPA. | Pass, using the fallback |
| G6 Database | Query through the pooled string with `prepare_threshold=None` | Server 18.6, 0 prepared statements after 7 runs. Queries took 246 ms on the first call and 33 ms after. | Pass |
| G7 Model API | `deepseek-flash` responds with thinking disabled and streams | First token in 1.84 s locally with thinking disabled; real answers also stream on the Vercel preview. | Pass |

## Changes from the plan

- `vercel.json` now uses Vercel Services: a `web` service (Vite, SPA rewrite to
  `index.html`) and an `api` service (`framework: fastapi`, entrypoint `api.index:app`). The
  model download runs as the `api` service's build command. Services are in beta.
- The `api/` directory no longer becomes file-based functions, so the underscore in
  `api/_routes` is no longer needed to stop extra functions. It still works, and is kept.
- Local `.env` values in quotes must have the quotes removed before they are sent to
  `vercel env add`. A quoted `DATABASE_URL` caused a 500 on the first try.

## Open items

- The project's first deployment went to production with the old configuration, so
  `taxwise-ng-beta.vercel.app` returns 404 until the next production deploy. Production has
  no env vars yet.
- Spike endpoints must be removed before the end of Phase 1.
- `scripts/fetch_model.sh` takes about 19 s per build, unless Vercel's build cache keeps
  `models/`.
