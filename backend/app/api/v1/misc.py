from fastapi import APIRouter, Depends, File, Form, Query, UploadFile
from fastapi.responses import Response

from app.api.sse import first_then_stream
from app.core.config import get_settings
from app.core.errors import AppError
from app.core.security import Principal, current_user
from app.pipeline.pdf import is_pdf
from app.schemas.api import ChatIn, ProjectIn, ProjectPatch, TokenIn
from app.search.hybrid import search as hybrid_search
from app.services import batches, chat, images, projects, tokens, usage
from app.storage import LocalStorage, get_storage

router = APIRouter()


# ── images ──
@router.post("/images", tags=["images"], status_code=201)
async def upload_image(
    file: UploadFile = File(...), project_id: str | None = Form(None), user: Principal = Depends(current_user)
):
    limit = get_settings().max_upload_mb * 1024 * 1024
    raw = await file.read(limit + 1)
    if len(raw) > limit:
        raise AppError(
            "IMAGE_TOO_LARGE", f"Images must be {get_settings().max_upload_mb} MB or smaller.", 413
        )
    return await images.upload(user.user_id, raw, file.filename or "image", project_id or None)


# ── batches: several images and/or PDFs, one analysis per image or page ──
@router.post("/batches", tags=["batches"], status_code=202)
async def create_batch(
    files: list[UploadFile] = File(...),
    mode: str = Form("auto"),
    project_id: str | None = Form(None),
    label: str | None = Form(None),
    user: Principal = Depends(current_user),
):
    s = get_settings()
    if len(files) > s.max_batch_items:
        raise AppError("BATCH_TOO_LARGE", f"A batch can have at most {s.max_batch_items} files.", 413)
    read: list[tuple[bytes, str]] = []
    for f in files:
        raw = await f.read(s.max_pdf_mb * 1024 * 1024 + 1)
        name = f.filename or "file"
        limit_mb = s.max_pdf_mb if is_pdf(raw) else s.max_upload_mb
        if len(raw) > limit_mb * 1024 * 1024:
            raise AppError("IMAGE_TOO_LARGE", f"{name}: files must be {limit_mb} MB or smaller.", 413)
        read.append((raw, name))
    return await batches.create(user.user_id, read, mode, project_id or None, label)


@router.get("/batches/{batch_id}", tags=["batches"])
async def get_batch(batch_id: str, user: Principal = Depends(current_user)):
    return await batches.get(user.user_id, batch_id)


@router.delete("/images/{image_id}", tags=["images"], status_code=204)
async def delete_image(image_id: str, user: Principal = Depends(current_user)):
    await images.delete(user.user_id, image_id)


@router.get("/files/{path:path}", tags=["images"], include_in_schema=False)
async def local_file(path: str, exp: int, sig: str):
    """Development only: serves sanitised images behind an HMAC-signed, expiring URL. Production uses a
    private Supabase bucket, so user files are never served from the API origin there."""
    storage = get_storage()
    if not isinstance(storage, LocalStorage) or not storage.check_signature(path, exp, sig):
        raise AppError("FORBIDDEN", "This link is invalid or has expired.", 403)
    data = await storage.get(path)
    media = "image/jpeg" if path.endswith(".jpg") else "image/png"
    return Response(
        data,
        media_type=media,
        headers={
            "Cache-Control": "private, max-age=3000",
            "Content-Security-Policy": "default-src 'none'; sandbox",
            "X-Content-Type-Options": "nosniff",
            "Cross-Origin-Resource-Policy": "cross-origin",
        },
    )


# ── search ──
@router.get("/search", tags=["search"])
async def search(
    q: str = Query(..., min_length=1, max_length=200),
    project_id: str | None = None,
    mode: str | None = None,
    limit: int = Query(20, ge=1, le=50),
    user: Principal = Depends(current_user),
):
    return await hybrid_search(user.user_id, q, project_id=project_id, mode=mode, limit=limit)


# ── projects ──
@router.get("/projects", tags=["projects"])
async def list_projects(user: Principal = Depends(current_user)):
    return await projects.list_(user.user_id)


@router.post("/projects", tags=["projects"], status_code=201)
async def create_project(body: ProjectIn, user: Principal = Depends(current_user)):
    return await projects.create(user.user_id, body.name, body.description)


@router.get("/projects/{project_id}", tags=["projects"])
async def get_project(project_id: str, user: Principal = Depends(current_user)):
    return await projects.get(user.user_id, project_id)


@router.patch("/projects/{project_id}", tags=["projects"])
async def update_project(project_id: str, body: ProjectPatch, user: Principal = Depends(current_user)):
    return await projects.update(user.user_id, project_id, body.name, body.description)


@router.delete("/projects/{project_id}", tags=["projects"], status_code=204)
async def delete_project(project_id: str, user: Principal = Depends(current_user)):
    await projects.delete(user.user_id, project_id)


@router.post("/projects/{project_id}/chat", tags=["projects"])
async def project_chat(project_id: str, body: ChatIn, user: Principal = Depends(current_user)):
    return await first_then_stream(chat.project_chat_stream(user.user_id, project_id, body.message))


# ── usage, stats, tokens, account ──
@router.get("/usage", tags=["account"])
async def get_usage(user: Principal = Depends(current_user)):
    return await usage.today(user.user_id)


@router.get("/stats", tags=["account"])
async def get_stats(user: Principal = Depends(current_user)):
    return await usage.stats(user.user_id)


@router.get("/tokens", tags=["account"])
async def list_tokens(user: Principal = Depends(current_user)):
    return await tokens.list_(user.user_id)


@router.post("/tokens", tags=["account"], status_code=201)
async def create_token(body: TokenIn, user: Principal = Depends(current_user)):
    if user.via == "token":
        raise AppError("FORBIDDEN", "API tokens cannot create other tokens.", 403)
    return await tokens.create(user.user_id, body.label)


@router.delete("/tokens/{token_id}", tags=["account"], status_code=204)
async def revoke_token(token_id: str, user: Principal = Depends(current_user)):
    await tokens.revoke(user.user_id, token_id)


@router.delete("/account", tags=["account"], status_code=204)
async def delete_account(user: Principal = Depends(current_user)):
    if user.via == "token":
        raise AppError("FORBIDDEN", "Delete your account from the app, not with an API token.", 403)
    await images.delete_account(user.user_id)
