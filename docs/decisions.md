# Design decisions

Short records of choices that are not obvious from the code.

## 1. The job queue lives in Postgres

Jobs are claimed with `FOR UPDATE SKIP LOCKED`. Each worker heartbeats its claim, and a sweeper requeues claims whose heartbeat is older than `JOB_STALE_S`. Provider errors that can be retried requeue the job with a backoff `run_after`. After `JOB_MAX_ATTEMPTS` the analysis fails and the quota is refunded.
*Why:* one less service to run (no Redis or broker), and job state commits in the same transaction as the analysis row. This is enough to well past the expected load; when it isn't, the `claim`/`process` interface is the seam to swap.

## 2. Progress over SSE, with replay

Every pipeline event is written to `job_events` before it is sent. The events endpoint replays from `Last-Event-ID`, so a reload or dropped connection loses nothing. The frontend reads SSE over `fetch`, not `EventSource`, because it needs to send an `Authorization` header.

## 3. The model fills a schema; code owns the rest

The schema the model sees is derived from the Pydantic `ContextDoc` with code-owned fields removed: `verified`, `palette`, `image_meta`, the re-read results and the versions. Validation includes semantic checks (box ordering, ids that point to real elements), not only JSON shape. One repair retry runs with the errors quoted back to the model, then an optional escalation model. After that, whatever validates is salvaged and the analysis is marked `partial`.

## 4. Verify by re-reading crops

Low-confidence text is cropped and re-read by a second, narrower call (at most `VERIFY_CAP` per image). When the readings agree the item is marked verified. When they disagree, both readings go into `uncertain[]` for the user to resolve. Nothing is silently replaced.

## 5. pgvector is optional

With the extension, `context_chunks.embedding` is `vector(768)` with an HNSW index. Without it (e.g. Homebrew Postgres 17, which has no bottle), the column is `real[]` and cosine similarity is computed in numpy over the user's chunks. Search fuses full-text and vector results with reciprocal rank fusion (k=60), so either half can be missing and search still works.

## 6. Deterministic offline provider

`FakeProvider` looks recordings up by the sha256 of the sanitised image, then by perceptual hash (dHash within 6 bits). Otherwise it segments the image offline and says plainly that no model read it. Tests and the UI therefore run with no API key and no network, and the recordings are produced by `RecordingProvider` wrapped around a real provider.

## 7. Blocks are rendered on the server

Markdown blocks come from Jinja templates, each bound to one JSON path. Edits are stored as overrides on a new version, so the structured JSON stays the source of truth. Regenerating a block the user edited returns a proposal and a diff instead of overwriting the edit.
