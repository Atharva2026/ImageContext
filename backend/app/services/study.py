"""Flashcards and quiz questions from a project's analyses. Every card points back at the analysis and the
element boxes it came from; anything the model returns that does not resolve to a real element is dropped."""

from __future__ import annotations

import json

from app.core.config import get_settings
from app.core.errors import AppError, NotFound
from app.db.session import execute, fetch_all, fetch_one, tx
from app.pipeline.elements import elements
from app.pipeline.render import plain_title
from app.prompts import load_prompt
from app.providers.base import ProviderError, cost_usd, get_provider
from app.schemas.context import ContextDoc, load_doc
from app.storage import get_storage

MAX_ANALYSES = 20
MAX_CARDS = 40
MAX_QUESTIONS = 15
MATERIAL_CHARS = 60_000

STUDY_SCHEMA = {
    "type": "object",
    "properties": {
        "cards": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "front": {"type": "string"},
                    "back": {"type": "string"},
                    "analysis_id": {"type": "string"},
                    "ref_ids": {"type": "array", "items": {"type": "string"}},
                },
                "required": ["front", "back", "analysis_id", "ref_ids"],
            },
        },
        "questions": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "question": {"type": "string"},
                    "options": {"type": "array", "items": {"type": "string"}},
                    "answer": {"type": "integer"},
                    "explanation": {"type": "string"},
                    "analysis_id": {"type": "string"},
                    "ref_ids": {"type": "array", "items": {"type": "string"}},
                },
                "required": ["question", "options", "answer", "explanation", "analysis_id", "ref_ids"],
            },
        },
    },
    "required": ["cards", "questions"],
}


def material(analysis_id: str, doc: ContextDoc) -> dict:
    """What the model studies from: readable facts with their element ids, nothing code-owned."""
    low = get_settings().verify_threshold
    ok = lambda it: it.confidence >= low or it.verified  # noqa: E731
    p = doc.payload
    out: dict = {
        "analysis_id": analysis_id,
        "title": plain_title(doc.title),
        "mode": p.mode,
        "summary": doc.summary,
        "facts": [
            {"ref": t.id, "role": t.role, "text": t.text}
            for t in doc.text
            if ok(t) and t.text != "UNREADABLE"
        ][:60],
    }
    if p.mode == "diagram":
        names = {e.id: e.text for e in p.entities}
        out["relationships"] = [
            {
                "from": names.get(r.from_id),
                "to": names.get(r.to_id),
                "label": r.label,
                "refs": [r.from_id, r.to_id],
            }
            for r in p.relationships
            if r.from_id in names and r.to_id in names
        ]
        out["steps"] = p.process_steps
        out["explanation"] = p.explanation
    elif p.mode == "chart":
        out["chart"] = {"title": p.title, "x": p.x_axis.label, "y": p.y_axis.label, "unit": p.y_axis.unit}
        out["series"] = [
            {"ref": s.id, "name": s.name, "points": [[pt.x, pt.y] for pt in s.points]}
            for s in p.series
            if ok(s)
        ]
        out["trends"] = p.trends
    elif p.mode == "document":
        out["equations"] = [{"ref": e.id, "latex": e.latex} for e in p.equations if ok(e)]
    out["tables"] = [
        {"ref": t.id, "caption": t.caption, "has_header": t.has_header, "rows": t.rows}
        for t in doc.tables
        if ok(t)
    ]
    return out


def _clean(raw: dict | None, valid: dict[str, set[str]]) -> tuple[list[dict], list[dict]]:
    """Keep only cards and questions that point at real elements, de-duplicated, within limits."""
    raw = raw if isinstance(raw, dict) else {}

    def refs(item: dict) -> list[str] | None:
        ids = valid.get(str(item.get("analysis_id")))
        if ids is None:
            return None
        kept = [r for r in item.get("ref_ids") or [] if isinstance(r, str) and r in ids]
        return list(dict.fromkeys(kept)) or None

    cards, seen = [], set()
    for c in raw.get("cards") or []:
        if not isinstance(c, dict):
            continue
        front, back = str(c.get("front") or "").strip(), str(c.get("back") or "").strip()
        r = refs(c)
        if not front or not back or r is None or front.lower() in seen:
            continue
        seen.add(front.lower())
        cards.append({"front": front[:400], "back": back[:600], "analysisId": c["analysis_id"], "refIds": r})

    questions, seen = [], set()
    for q in raw.get("questions") or []:
        if not isinstance(q, dict):
            continue
        text = str(q.get("question") or "").strip()
        opts = [str(o).strip() for o in q.get("options") or [] if str(o).strip()]
        ans = q.get("answer")
        r = refs(q)
        if (
            not text
            or r is None
            or not 3 <= len(opts) <= 5
            or len({o.lower() for o in opts}) != len(opts)
            or not isinstance(ans, int)
            or not 0 <= ans < len(opts)
            or text.lower() in seen
        ):
            continue
        seen.add(text.lower())
        questions.append(
            {
                "question": text[:400],
                "options": [o[:200] for o in opts],
                "answer": ans,
                "explanation": str(q.get("explanation") or "").strip()[:600],
                "analysisId": q["analysis_id"],
                "refIds": r,
            }
        )
    return cards[:MAX_CARDS], questions[:MAX_QUESTIONS]


async def _project_docs(conn, owner: str, project_id: str) -> list[tuple[dict, ContextDoc]]:
    p = await fetch_one(
        conn, "select id from projects where id = cast(:p as uuid) and owner_id = :o", p=project_id, o=owner
    )
    if not p:
        raise NotFound("Project")
    rows = await fetch_all(
        conn,
        """select a.id, a.created_at, v.json_content, v.version_no
           from analyses a join context_versions v on v.id = a.current_version_id
           where a.project_id = :p and a.owner_id = :o and a.status in ('succeeded', 'partial')
           order by a.created_at desc limit :n""",
        p=p["id"],
        o=owner,
        n=MAX_ANALYSES,
    )
    return [(r, load_doc(r["json_content"])) for r in rows]


async def generate(owner: str, project_id: str) -> dict:
    async with tx() as conn:
        docs = await _project_docs(conn, owner, project_id)
    if not docs:
        raise AppError("NOTHING_TO_STUDY", "This project has no finished analyses to study from yet.", 422)

    mats, size = [], 0
    for r, doc in reversed(docs):  # oldest first, like a course
        m = material(str(r["id"]), doc)
        size += len(json.dumps(m, ensure_ascii=False))
        if size > MATERIAL_CHARS and mats:
            break
        mats.append(m)
    valid = {m["analysis_id"]: {e["id"] for e in elements(doc)} for (r, doc), m in zip(reversed(docs), mats)}

    provider = get_provider()
    prompt = (
        f"Write up to {MAX_CARDS} flashcards and up to {MAX_QUESTIONS} quiz questions from this material.\n"
        "<material>\n" + json.dumps(mats, ensure_ascii=False) + "\n</material>"
    )
    try:
        res = await provider.complete_json(
            load_prompt("study", "v1"), prompt, STUDY_SCHEMA, task="study", material={"analyses": mats}
        )
    except ProviderError as exc:
        raise AppError(
            exc.code or "PROVIDER_ERROR",
            exc.user_message or "The model could not write study material just now.",
            502,
            exc.retryable,
        ) from None
    cards, questions = _clean(res.parsed, valid)
    if not cards and not questions:
        raise AppError(
            "STUDY_EMPTY", "The material did not have enough readable facts to study from.", 422, True
        )

    sources = {
        r_id: {"version": next(r["version_no"] for r, _ in docs if str(r["id"]) == r_id)} for r_id in valid
    }
    async with tx() as conn:
        await fetch_one(
            conn,
            """insert into study_sets (owner_id, project_id, model, cards, questions, sources)
               values (:o, cast(:p as uuid), :m, cast(:c as jsonb), cast(:q as jsonb), cast(:s as jsonb))
               returning id""",
            o=owner,
            p=project_id,
            m=res.model,
            c=json.dumps(cards, ensure_ascii=False),
            q=json.dumps(questions, ensure_ascii=False),
            s=json.dumps(sources),
        )
        await execute(
            conn,
            "insert into usage_events (owner_id, kind, input_tokens, output_tokens, cost_usd) values (:o,'study',:i,:t,:c)",
            o=owner,
            i=res.input_tokens,
            t=res.output_tokens,
            c=cost_usd(res.input_tokens, res.output_tokens),
        )
    return await latest(owner, project_id)


async def latest(owner: str, project_id: str) -> dict:
    """The newest study set, with each source analysis's image and the boxes the cards point at."""
    async with tx() as conn:
        s = await fetch_one(
            conn,
            """select s.* from study_sets s join projects p on p.id = s.project_id
               where s.project_id = cast(:p as uuid) and s.owner_id = :o
               order by s.created_at desc limit 1""",
            p=project_id,
            o=owner,
        )
        if not s:
            raise NotFound("Study set")
        ids = list((s["sources"] or {}).keys())
        rows = await fetch_all(
            conn,
            """select a.id, i.storage_path, i.width, i.height, i.original_filename, v.json_content, v.version_no
               from analyses a join images i on i.id = a.image_id
               join context_versions v on v.id = a.current_version_id
               where a.owner_id = :o and a.id = any(cast(:ids as uuid[]))""",
            o=owner,
            ids=ids,
        )
    storage = get_storage()
    sources = {}
    for r in rows:
        doc = load_doc(r["json_content"])
        sources[str(r["id"])] = {
            "title": plain_title(doc.title),
            "image": {
                "url": await storage.signed_url(r["storage_path"]),
                "width": r["width"],
                "height": r["height"],
                "filename": r["original_filename"],
            },
            "boxes": {e["id"]: e["box_2d"] for e in elements(doc) if e["box_2d"]},
            "changedSince": r["version_no"] != (s["sources"] or {}).get(str(r["id"]), {}).get("version"),
        }
    # Cards whose analysis was deleted since are dropped rather than shown without a source.
    return {
        "id": str(s["id"]),
        "projectId": project_id,
        "createdAt": s["created_at"].isoformat(),
        "model": s["model"],
        "cards": [c for c in s["cards"] if c["analysisId"] in sources],
        "questions": [q for q in s["questions"] if q["analysisId"] in sources],
        "sources": sources,
    }
