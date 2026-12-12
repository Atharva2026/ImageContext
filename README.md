# ImageContext AI

Turns screenshots, diagrams, handwritten notes and charts into structured, searchable context. Every finding is pinned to a region of the image, and anything the model isn't sure of is flagged, not guessed.

```
frontend/     Vite + React + TS + Tailwind. Mocks when VITE_API_URL is unset.
backend/      FastAPI, Postgres job queue, 10-stage pipeline, hybrid search, chat, exports.
mcp_server/   MCP server: search_contexts, get_context, analyze_image.
extension/    Chrome extension: analyse the visible part of the current tab.
desktop/      macOS shortcut script: select part of the screen and analyse it.
evals/        Golden set + harness that scores a model/prompt version.
docs/         Design decisions.
```

What you can do with it:

- **Analyse one image.** Drop, paste or pick a screenshot, diagram, note or chart. You get elements with boxes, text, a palette, and Markdown/JSON you can edit, export, chat with and search.
- **Batches and PDFs.** Drop several files at once, or a PDF (up to 30 pages). Each image or page becomes its own analysis, and the batch page shows progress. Inside a batch, `[` and `]` step between pages. The whole batch is checked first (types, sizes, daily quota), so either all of it is stored or none of it is.
- **Ask about a region.** On an analysis, press `R` (or "Ask about a region") and drag a box. The crop goes to the model with your question. If the answer is useful, name it and add it as a verified element; that saves a new version and the element becomes searchable.
- **Tables.** Tables in an image come out as rows you can copy as CSV or download (`format=csv`), and they appear as Markdown tables in the export.
- **Compare two versions.** From an analysis, "Compare…" picks another one (say v1 and v2 of a design) and shows what was added, removed, moved, resized or reworded, plus palette changes, with the boxes drawn on both images. Try it with `samples/travel-dashboard.png` and `samples/travel-dashboard-v2.png`.
- **Share read-only.** "Share" makes a link (`/s/<token>`) that shows the image, boxes, elements, tables and text, but not chat, projects or costs. Links count views and can be revoked; a revoked link shows nothing. Set `PUBLIC_APP_URL` to the frontend's address so links point at it.
- **Flashcards and a quiz.** On a project, "Study" writes flashcards and multiple-choice questions from its analyses. Every card links back to the box on the image it came from; anything the model returns that does not point at a real element is dropped.
- **Obsidian and Notion.** Export → "Obsidian note" downloads a zip with a Markdown note (frontmatter and tags) and the image beside it. For Notion, connect an internal integration and a parent page in Settings; Export → "Send to Notion" then creates a page with the image, headings, lists and tables. The Notion token is stored encrypted.
- **Analyse a web page.** Paste a link under the drop zone and the server screenshots the page in a headless browser, then analyses it. It is off by default; see "Web page capture" below.
- **Admin.** Signed-in users whose ids are in `ADMIN_USER_IDS` get an Admin page: analyses, failure and cache rates, latency, cost per user and per day, how each prompt version and model performs, the top errors, and the eval history from `evals/reports`. Everyone else gets a 404, and so do dev mode and API tokens, whatever the list says.
- **From the browser or the desktop.** The [extension](extension/README.md) analyses the current tab; the [desktop script](desktop/README.md) analyses whatever area of the screen you select, bound to a key through Shortcuts.

## Run it

**1. Database.** Either Docker (Postgres 17 + pgvector):

```bash
docker compose up -d db
```

or a local Postgres 17 on port 54329 with databases `imagecontext` and `imagecontext_test`. Without pgvector the backend falls back to cosine in numpy (fine for one user, see docs/decisions.md).

**2. Backend.**

```bash
cd backend && uv sync && cp .env.example .env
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

Leave `VITE_API_URL` unset to run the UI on its in-memory mocks. The mocks cover single analyses; batches, compare, sharing, study sets, Notion, web pages and the admin page need the backend.

**Web page capture (optional).** It uses Playwright, which is not part of the default install:

```bash
cd backend && uv sync --extra web && .venv/bin/playwright install chromium
```

Then set `URL_CAPTURE_ENABLED=true` in `backend/.env`. To use an installed Google Chrome instead of downloading Chromium, set `URL_CAPTURE_BROWSER=chrome`. The server only fetches http(s) on ports 80 and 443, refuses links with credentials, and checks every request the page makes (redirects, scripts, images) against private, loopback and link-local addresses, so a pasted link cannot reach your internal network.

## Docker

The whole stack (Postgres + pgvector, migrations, API, a separate worker):

```bash
docker compose up --build
```

It reads `backend/.env` if it exists. The API is on port 8000; run the frontend as above with `VITE_API_URL=http://localhost:8000`.

## Sign-in

Three modes, set with `AUTH_MODE` in `backend/.env`:

- **`local` (default): built-in accounts.** People create an account with an email and password on the sign-in screen. Passwords are hashed with scrypt; sessions are tokens signed with `SIGNING_SECRET` and last 14 days. Five wrong passwords lock an account for 15 minutes. "Sign out everywhere" in Settings ends every session. Set `LOCAL_SIGNUP=false` once everyone who needs an account has one. There is no password reset by email yet.
- **`supabase`: Supabase Auth**, with magic links and email confirmation. See below.
- **`dev`: no sign-in.** Every request is one shared dev user. Only for working on the code alone, never on a server other people can reach.

For Supabase, create a project, then set:

- in `frontend/.env`: `VITE_SUPABASE_URL` and `VITE_SUPABASE_ANON_KEY`. The app then shows a sign-in page (email + password, or a magic link).
- in `backend/.env`: `AUTH_MODE=supabase` and `SUPABASE_URL` (tokens are checked against the project's JWKS), or `SUPABASE_JWT_SECRET` for HS256 projects.

## Tests and evals

```bash
cd backend && .venv/bin/python -m pytest -q
```

106 tests: unit tests (schema, ingest/EXIF stripping, validation, render, search, retry/breaker, quota errors), plus integration tests against Postgres. The integration tests cover the full pipeline, two-user isolation, repair and partial results, requeue on provider errors and the refund, stale-heartbeat sweep, cache, quota, block editing and versions, exports (including CSV and the Obsidian zip), chat, tokens, cascade delete, signed URLs, Supabase token checks, built-in accounts (sign-up, lockout, forged and revoked sessions), batches and PDFs, region questions, compare, share links, study sets, the Notion push (against a fake Notion API), web page capture and its address checks, and the admin view.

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

- `ENV=prod`, `AUTH_MODE=local` or `supabase`, a real `SIGNING_SECRET`. The app refuses to start without the last two. `SIGNING_SECRET` also encrypts saved Notion tokens, so changing it signs everyone out (built-in accounts) and means users connect Notion again.
- `PUBLIC_APP_URL` set to the frontend's public address, so share links work.
- `ADMIN_USER_IDS` set to the people who run the server. Find your id with `select id, email from accounts;`.
- `STORAGE_BACKEND=supabase` with a private bucket; images are only ever served through signed URLs.
- Postgres with pgvector (Supabase has it). RLS policies are created by the migration when `auth.uid()` exists.
