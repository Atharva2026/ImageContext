"""Built-in accounts (AUTH_MODE=local). /config is public so the frontend knows which sign-in to show."""

from fastapi import APIRouter, Depends

from app.core.config import get_settings
from app.core.errors import AppError
from app.core.security import Principal, current_user
from app.schemas.api import Credentials
from app.services import accounts

router = APIRouter(prefix="/auth", tags=["auth"])


@router.get("/config")
async def auth_config():
    s = get_settings()
    return {"mode": s.auth_mode, "signup": s.auth_mode == "local" and s.local_signup}


def _local_only() -> None:
    if get_settings().auth_mode != "local":
        raise AppError("NOT_AVAILABLE", "Built-in accounts are not turned on (AUTH_MODE=local).", 404)


@router.post("/signup", status_code=201)
async def sign_up(body: Credentials):
    _local_only()
    return await accounts.sign_up(body.email, body.password)


@router.post("/login")
async def sign_in(body: Credentials):
    _local_only()
    return await accounts.sign_in(body.email, body.password)


@router.get("/me")
async def me(user: Principal = Depends(current_user)):
    _local_only()
    return await accounts.me(user.user_id)


@router.post("/logout-all", status_code=204)
async def sign_out_everywhere(user: Principal = Depends(current_user)):
    """Ends every session for this account, on every device."""
    _local_only()
    if user.via != "jwt":
        raise AppError("FORBIDDEN", "Sign in with your password to do this.", 403)
    await accounts.sign_out_everywhere(user.user_id)
