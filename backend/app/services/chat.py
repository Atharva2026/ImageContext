"""Follow-up chat (blueprint §10): single-image chat citing element ids, and project-level RAG chat.
Answers stream over SSE; messages are stored; long threads get a rolling summary."""

from __future__ import annotations

import re
from collections.abc import AsyncIterator

from app.core.config import get_settings
from app.core.errors import AppError
from app.db.session import execute, fetch_all, fetch_one, tx
from app.pipeline.elements import elements
from app.pipeline.render import render_block
from app.prompts import load_prompt
from app.providers.base import ProviderError, cost_usd, estimate_tokens, get_provider
from app.search.hybrid import search
from app.services.analyses import _load_current
from app.services.projects import get as get_project
from app.storage import get_storage

CITE = re.compile(r"\[(el_\d+)\]")
KEEP_RECENT = 8
SUMMARISE_AFTER = 16


def _iso(dt) -> str:
    return dt.isoformat().replace("+00:00", "Z")


async def history(owner: str, analysis_id: str) -> list[dict]:
    a, _, _ = await _load_current(owner, analysis_id)
    async with tx() as conn:
        rows = await fetch_all(
            conn,
            "select * from chat_messages where analysis_id=:a and role <> 'summary' order by created_at",
            a=a["id"],
        )
    return [
        {
            "id": str(r["id"]),
            "role": r["role"],
            "content": r["content"],
            "citedIds": list(r["cited_ids"] or []),
        }
        for r in rows
    ]


async def _thread(analysis_id: str) -> list[dict]:
    """Rolling summary + the most recent turns."""
    async with tx() as conn:
        summary = await fetch_one(
            conn,
            "select content, created_at from chat_messages where analysis_id=:a and role='summary' order by created_at desc limit 1",
            a=analysis_id,
        )
        rows = await fetch_all(
            conn,
            """select role, content from chat_messages where analysis_id=:a and role <> 'summary'
               and (cast(:since as timestamptz) is null or created_at > cast(:since as timestamptz))
               order by created_at""",
            a=analysis_id,
            since=summary["created_at"] if summary else None,
        )
    msgs = [{"role": r["role"], "content": r["content"]} for r in rows]
    if summary:
        msgs = [
            {"role": "user", "content": "Summary of our earlier conversation:\n" + summary["content"]},
            *msgs,
        ]
    return msgs


async def _maybe_summarise(analysis_id: str, owner: str) -> None:
    async with tx() as conn:
        last = await fetch_one(
            conn,
            "select created_at from chat_messages where analysis_id=:a and role='summary' order by created_at desc limit 1",
            a=analysis_id,
        )
        rows = await fetch_all(
            conn,
            """select role, content, created_at from chat_messages where analysis_id=:a and role <> 'summary'
               and (cast(:since as timestamptz) is null or created_at > cast(:since as timestamptz)) order by created_at""",
            a=analysis_id,
            since=last["created_at"] if last else None,
        )
    if len(rows) < SUMMARISE_AFTER:
        return
    older = rows[:-KEEP_RECENT]
    transcript = "\n".join(f"{r['role']}: {r['content']}" for r in older)
    try:
        res = await get_provider().complete_text(load_prompt("summary", "v1"), transcript)
    except ProviderError:
        return
    async with tx() as conn:
        await execute(
            conn,
            "insert into chat_messages (analysis_id, owner_id, role, content, created_at) values (:a, :o, 'summary', :c, :t)",
            a=analysis_id,
            o=owner,
            c=res.raw_text[:4000],
            t=older[-1]["created_at"],
        )


async def chat_stream(owner: str, analysis_id: str, message: str) -> AsyncIterator[tuple[str, dict]]:
    s = get_settings()
    message = message.strip()
    if not message:
        raise AppError("EMPTY_MESSAGE", "Write a question first.", 422)
    if len(message) > 4000:
        raise AppError("MESSAGE_TOO_LONG", "Questions can be at most 4,000 characters.", 422)
    a, doc, overrides = await _load_current(owner, analysis_id)
    if a["chat_count"] >= s.max_chat_per_analysis:
        raise AppError("CHAT_LIMIT", "This analysis has reached its chat limit.", 429)
    els = elements(doc)
    ids = {e["id"] for e in els}
    context = {
        "summary": overrides.get("summary", doc.summary),
        "image_type": doc.image_type,
        "elements": [{k: e[k] for k in ("id", "kind", "label", "confidence", "box_2d")} for e in els],
        "structure": overrides.get("payload", render_block(doc, "payload")),
        "uncertain": [u.model_dump(exclude_none=True) for u in doc.uncertain],
        "notes": overrides.get("notes"),
    }
    thread = await _thread(str(a["id"]))
    async with tx() as conn:
        user_row = await fetch_one(
            conn,
            "insert into chat_messages (analysis_id, owner_id, role, content, tokens) values (:a,:o,'user',:c,:t) returning id",
            a=a["id"],
            o=owner,
            c=message,
            t=estimate_tokens(message),
        )
        await execute(conn, "update analyses set chat_count = chat_count + 1 where id=:id", id=a["id"])
    assert user_row
    yield "message", {"id": str(user_row["id"]), "role": "user", "content": message, "citedIds": []}

    image = await get_storage().get(a["storage_path"])
    parts: list[str] = []
    try:
        async for token in get_provider().chat(
            image, context, [*thread, {"role": "user", "content": message}], system=load_prompt("chat", "v1")
        ):
            parts.append(token)
            yield "token", {"text": token}
    except ProviderError as exc:
        yield (
            "error",
            {
                "code": "PROVIDER_ERROR",
                "message": "The answer could not be generated. Try again.",
                "retryable": exc.retryable,
            },
        )
        return
    answer = "".join(parts).strip()
    cited = list(dict.fromkeys(c for c in CITE.findall(answer) if c in ids))
    in_tok = estimate_tokens(str(context)) + 1290
    out_tok = estimate_tokens(answer)
    async with tx() as conn:
        row = await fetch_one(
            conn,
            """insert into chat_messages (analysis_id, owner_id, role, content, cited_ids, tokens)
               values (:a,:o,'assistant',:c,:ids,:t) returning id""",
            a=a["id"],
            o=owner,
            c=answer,
            ids=cited,
            t=out_tok,
        )
        await execute(
            conn,
            "insert into usage_events (owner_id, analysis_id, kind, input_tokens, output_tokens, cost_usd) values (:o,:a,'chat',:i,:t,:c)",
            o=owner,
            a=a["id"],
            i=in_tok,
            t=out_tok,
            c=cost_usd(in_tok, out_tok),
        )
    assert row
    yield (
        "done",
        {"message": {"id": str(row["id"]), "role": "assistant", "content": answer, "citedIds": cited}},
    )
    await _maybe_summarise(str(a["id"]), owner)


PROJECT_REF = re.compile(r"\[an:([0-9a-f]{8})(?:#(el_\d+))?\]")


async def project_chat_stream(owner: str, project_id: str, message: str) -> AsyncIterator[tuple[str, dict]]:
    """'Ask across my images': retrieve top chunks with hybrid search, answer with citations to analyses."""
    message = message.strip()
    if not message:
        raise AppError("EMPTY_MESSAGE", "Write a question first.", 422)
    await get_project(owner, project_id)
    hits = await search(owner, message, project_id=project_id, limit=10)
    refs: dict[str, dict] = {}
    passages = []
    for h in hits:
        short = h["analysisId"][:8]
        ref = f"an:{short}" + (f"#{h['elementId']}" if h["elementId"] else "")
        refs[short] = {"analysisId": h["analysisId"], "title": h["title"]}
        passages.append(f"[{ref}] ({h['title'] or 'untitled'} · {h['section']}) {h['snippet']}")
    async with tx() as conn:
        await execute(
            conn,
            "insert into chat_messages (project_id, owner_id, role, content) values (cast(:p as uuid),:o,'user',:c)",
            p=project_id,
            o=owner,
            c=message,
        )
    yield "sources", {"sources": [{**v, "ref": k} for k, v in refs.items()]}
    if not passages:
        answer = "None of the analyses in this project mention that."
        yield "token", {"text": answer}
    else:
        context = {"passages": "<passages>\n" + "\n".join(passages) + "\n</passages>"}
        parts: list[str] = []
        fake_elements = [
            {"id": h["elementId"] or "el_0", "label": h["label"], "kind": h["kind"]}
            for h in hits
            if h["elementId"]
        ]
        try:
            async for token in get_provider().chat(
                None,
                {**context, "elements": fake_elements},
                [{"role": "user", "content": message}],
                system=load_prompt("project_chat", "v1"),
            ):
                parts.append(token)
                yield "token", {"text": token}
        except ProviderError as exc:
            yield (
                "error",
                {
                    "code": "PROVIDER_ERROR",
                    "message": "The answer could not be generated.",
                    "retryable": exc.retryable,
                },
            )
            return
        answer = "".join(parts).strip()
    cited = [
        {"analysisId": refs[m.group(1)]["analysisId"], "elementId": m.group(2)}
        for m in PROJECT_REF.finditer(answer)
        if m.group(1) in refs
    ]
    async with tx() as conn:
        row = await fetch_one(
            conn,
            """insert into chat_messages (project_id, owner_id, role, content, cited_ids)
               values (cast(:p as uuid),:o,'assistant',:c,:ids) returning id""",
            p=project_id,
            o=owner,
            c=answer,
            ids=[f"{c['analysisId']}#{c['elementId'] or ''}" for c in cited],
        )
    assert row
    yield (
        "done",
        {"message": {"id": str(row["id"]), "role": "assistant", "content": answer, "citations": cited}},
    )
