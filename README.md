# ImageContext AI

Turns screenshots, diagrams, handwritten notes and charts into structured, searchable context. Every finding is pinned to a region of the image, and anything the model isn't sure of is flagged, not guessed.

```
frontend/     Vite + React + TS + Tailwind. Mocks when VITE_API_URL is unset.
backend/      FastAPI, Postgres job queue, 10-stage pipeline, hybrid search, chat, exports.
mcp_server/   MCP server: search_contexts, get_context, analyze_image.
evals/        Golden set + harness that scores a model/prompt version.
docs/         Design decisions.
```

What you can do with it:

- **Analyse one image.** Drop, paste or pick a screenshot, diagram, note or chart. You get elements with boxes, text, a palette, and Markdown/JSON you can edit, export, chat with and search.
- **Batches and PDFs.** Drop several files at once, or a PDF (up to 30 pages). Each image or page becomes its own analysis, and the batch page shows progress. Inside a batch, `[` and `]` step between pages. The whole batch is checked first (types, sizes, daily quota), so either all of it is stored or none of it is.
- **Ask about a region.** On an analysis, press `R` (or "Ask about a region") and drag a box. The crop goes to the model with your question. If the answer is useful, name it and add it as a verified element; that saves a new version and the element becomes searchable.

## Run it

**1. Database.** Either Docker (Postgres 17 + pgvector):

```bash
docker compose up -d db
```

or a local Postgres 17 on port 54329 with databases `imagecontext` and `imagecontext_test`. Without pgvector the backend falls back to cosine in numpy (fine for one user, see docs/decisions.md).

**2. Backend.**

```bash
cd backend && uv sync && cp ../.env.example .env
```

```bash
cd backend && .venv/bin/alembic upgrade head
```

```bash
cd backend && .venv/bin/uvicorn app.main:app --port 8000
```

The API is at http://localhost:8000/api/v1 and the docs are at http://localhost:8000/docs. The worker runs inside the API process (set `WORKER_ENABLED=false` and run `python -m app.worker` to split it out).

With no `GEMINI_API_KEY` the **fake provider** answers. It replays recorded model outputs for the five samples in `backend/samples/`. For any other image it falls back to offline segmentation and says plainly that no model read the image. Set `GEMINI_API_KEY` for real analysis.

**3. Frontend against the backend.**

```bash
cd frontend && VITE_API_URL=http://localhost:8000 npm run dev
```

Leave `VITE_API_URL` unset to run the UI on its in-memory mocks.

## Docker

The whole stack (Postgres + pgvector, migrations, API, a separate worker):

```bash
docker compose up --build
```

It reads `backend/.env` if it exists. The API is on port 8000; run the frontend as above with `VITE_API_URL=http://localhost:8000`.

## Sign-in

Locally the backend runs with `AUTH_MODE=dev`: every request is one dev user, and no sign-in screen is shown. For real accounts, create a Supabase project, then set:

- in `frontend/.env`: `VITE_SUPABASE_URL` and `VITE_SUPABASE_ANON_KEY`. The app then shows a sign-in page (email + password, or a magic link).
- in `backend/.env`: `AUTH_MODE=supabase` and `SUPABASE_URL` (tokens are checked against the project's JWKS), or `SUPABASE_JWT_SECRET` for HS256 projects.

## Tests and evals

```bash
cd backend && .venv/bin/python -m pytest -q
```

64 tests: unit tests (schema, ingest/EXIF stripping, validation, render, search, retry/breaker, quota errors), plus integration tests against Postgres. The integration tests cover the full pipeline, two-user isolation, repair and partial results, requeue on provider errors and the refund, stale-heartbeat sweep, cache, quota, block editing and versions, exports, chat, tokens, cascade delete, signed URLs, Supabase token checks, batches and PDFs, and region questions.

```bash
cd frontend && npm run typecheck && npm test
```

CI (`.github/workflows/ci.yml`) runs all of this on every push, with Postgres + pgvector, ruff, the offline eval, the frontend build and a Docker build.

```bash
cd backend && .venv/bin/python ../evals/run.py --model gemini-3.8-flash
```

The eval writes `evals/reports/<stamp>-<model>-<prompt>.md` with recall, CER, chart error, box IoU, latency and cost. The scores mean something only with a real provider; under the fake provider only the five recorded samples are scored.

## MCP

```bash
IMAGECONTEXT_API_URL=http://localhost:8000 IMAGECONTEXT_TOKEN=ick_... backend/.venv/bin/python mcp_server/server.py
```

Create the token in Settings → API tokens (or `POST /api/v1/tokens`).

## Production checklist

- `ENV=prod`, `AUTH_MODE=supabase`, a real `SIGNING_SECRET`. The app refuses to start without the last two.
- `STORAGE_BACKEND=supabase` with a private bucket; images are only ever served through signed URLs.
- Postgres with pgvector (Supabase has it). RLS policies are created by the migration when `auth.uid()` exists.
