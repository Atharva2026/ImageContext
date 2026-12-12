import asyncio

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import Response

from app.api.sse import first_then_stream, sse_line, sse_response
from app.core.security import Principal, current_user
from app.db.session import fetch_all, fetch_one, tx
from app.pipeline.events import waiter
from app.schemas.api import (
    AcceptRegenerated,
    AnalysisAccepted,
    ChatIn,
    CreateAnalysis,
    EditBlock,
    ElementAdd,
    RegionAsk,
    Resolve,
)
from app.services import analyses as svc
from app.services import chat, exports, shares

router = APIRouter(prefix="/analyses", tags=["analyses"])


@router.post("", status_code=202, response_model=AnalysisAccepted)
async def create(body: CreateAnalysis, user: Principal = Depends(current_user)):
    return await svc.create(user.user_id, body.image_id, body.mode, body.custom_instructions, body.project_id)


@router.get("")
async def list_analyses(
    project_id: str | None = None,
    mode: str | None = None,
    cursor: str | None = None,
    limit: int = Query(30, ge=1, le=100),
    user: Principal = Depends(current_user),
):
    return await svc.list_(user.user_id, project_id=project_id, mode=mode, cursor=cursor, limit=limit)


@router.get("/{analysis_id}")
async def get(analysis_id: str, user: Principal = Depends(current_user)):
    return await svc.view(user.user_id, analysis_id)


@router.delete("/{analysis_id}", status_code=204)
async def delete(analysis_id: str, user: Principal = Depends(current_user)):
    await svc.delete(user.user_id, analysis_id)


@router.post("/{analysis_id}/retry", status_code=202, response_model=AnalysisAccepted)
async def retry(analysis_id: str, user: Principal = Depends(current_user)):
    return await svc.retry(user.user_id, analysis_id)


@router.get("/{analysis_id}/events")
async def events(analysis_id: str, request: Request, user: Principal = Depends(current_user)):
    """SSE progress: stage / element / error / done. Supports Last-Event-ID for reconnects."""
    async with tx() as conn:
        a = await svc._analysis(conn, user.user_id, analysis_id)
    aid = str(a["id"])
    try:
        last = int(request.headers.get("last-event-id") or 0)
    except ValueError:
        last = 0

    async def body():
        nonlocal last
        idle = 0.0
        while True:
            async with tx() as conn:
                rows = await fetch_all(
                    conn,
                    "select id, event, data from job_events where analysis_id=:a and id > :l order by id",
                    a=aid,
                    l=last,
                )
                status = await fetch_one(
                    conn, "select status, current_version_id from analyses where id=:a", a=aid
                )
            for r in rows:
                last = r["id"]
                yield sse_line(r["event"], r["data"], r["id"])
                if r["event"] == "done":
                    return
            if status and status["status"] in ("succeeded", "partial", "failed") and not rows:
                # finished before this client connected and its events were already sent
                yield sse_line("done", {"status": status["status"]})
                return
            if await request.is_disconnected():
                return
            ev = waiter(aid)
            ev.clear()
            try:
                await asyncio.wait_for(ev.wait(), timeout=0.5)
                idle = 0
            except TimeoutError:
                idle += 0.5
                if idle >= 15:
                    idle = 0
                    yield ": keep-alive\n\n"

    return sse_response(body())


@router.get("/{analysis_id}/versions")
async def versions(analysis_id: str, user: Principal = Depends(current_user)):
    return await svc.versions(user.user_id, analysis_id)


@router.get("/{analysis_id}/versions/{n}")
async def version(analysis_id: str, n: int, user: Principal = Depends(current_user)):
    return await svc.version(user.user_id, analysis_id, n)


@router.post("/{analysis_id}/versions/{n}/restore")
async def restore(analysis_id: str, n: int, user: Principal = Depends(current_user)):
    return await svc.restore(user.user_id, analysis_id, n)


@router.patch("/{analysis_id}/blocks/{path}")
async def edit_block(analysis_id: str, path: str, body: EditBlock, user: Principal = Depends(current_user)):
    return await svc.edit_block(user.user_id, analysis_id, path, body.content)


@router.delete("/{analysis_id}/blocks/{path}")
async def revert_block(analysis_id: str, path: str, user: Principal = Depends(current_user)):
    return await svc.revert_block(user.user_id, analysis_id, path)


@router.post("/{analysis_id}/blocks/{path}/regenerate")
async def regenerate_block(analysis_id: str, path: str, user: Principal = Depends(current_user)):
    return await svc.regenerate_block(user.user_id, analysis_id, path)


@router.post("/{analysis_id}/blocks/{path}/accept")
async def accept_block(
    analysis_id: str, path: str, body: AcceptRegenerated, user: Principal = Depends(current_user)
):
    return await svc.accept_regenerated(user.user_id, analysis_id, path, body.value)


@router.post("/{analysis_id}/uncertain/{ref_id}")
async def resolve(analysis_id: str, ref_id: str, body: Resolve, user: Principal = Depends(current_user)):
    return await svc.resolve_uncertain(user.user_id, analysis_id, ref_id, body.resolution)


@router.post("/{analysis_id}/regions/ask")
async def ask_region(analysis_id: str, body: RegionAsk, user: Principal = Depends(current_user)):
    """Ask about a box the user drew. Nothing is saved; add the answer with POST /elements."""
    return await svc.ask_region(user.user_id, analysis_id, body.box_2d, body.question)


@router.post("/{analysis_id}/elements", status_code=201)
async def add_element(analysis_id: str, body: ElementAdd, user: Principal = Depends(current_user)):
    return await svc.add_element(user.user_id, analysis_id, body.model_dump())


@router.post("/{analysis_id}/notion")
async def send_to_notion(analysis_id: str, user: Principal = Depends(current_user)):
    """Creates a page under the connected Notion parent page."""
    from app.services import integrations

    return await integrations.send_to_notion(user.user_id, analysis_id)


@router.post("/{analysis_id}/shares", status_code=201)
async def create_share(analysis_id: str, user: Principal = Depends(current_user)):
    """A read-only link anyone can open. Revoke it with DELETE /shares/{id}."""
    return await shares.create(user.user_id, analysis_id)


@router.get("/{analysis_id}/shares")
async def list_shares(analysis_id: str, user: Principal = Depends(current_user)):
    return await shares.list_for(user.user_id, analysis_id)


@router.get("/{analysis_id}/export")
async def export(
    analysis_id: str,
    format: str = Query("md", pattern="^(md|json|pack|tokens|csv|obsidian)$"),
    table: int = Query(1, ge=1, description="For format=csv: which table, counting from 1."),
    user: Principal = Depends(current_user),
):
    body, media, filename, extra = await exports.export(user.user_id, analysis_id, format, table)
    return Response(
        body,
        media_type=media if isinstance(body, bytes) else f"{media}; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            **extra,
            "Access-Control-Expose-Headers": "X-Token-Count, Content-Disposition",
        },
    )


@router.get("/{analysis_id}/chat")
async def chat_history(analysis_id: str, user: Principal = Depends(current_user)):
    return await chat.history(user.user_id, analysis_id)


@router.post("/{analysis_id}/chat")
async def chat_post(analysis_id: str, body: ChatIn, user: Principal = Depends(current_user)):
    """Streams: message (the stored question) → token… → done {message}. Answers cite [el_n]."""
    return await first_then_stream(chat.chat_stream(user.user_id, analysis_id, body.message))
