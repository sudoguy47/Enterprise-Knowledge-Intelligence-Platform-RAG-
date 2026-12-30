from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.models.identity import Organization, Workspace
from app.security.dependencies import AuthContext, get_auth_context
from app.security.rate_limit import rate_limiter
from app.services.auth_service import (
    confirm_password_reset,
    login_user,
    logout_user,
    register_user,
    request_password_reset,
    rotate_refresh_token,
)

router = APIRouter(prefix="/auth", tags=["auth"])


class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    full_name: str = Field(min_length=2, max_length=180)
    organization_name: str | None = Field(default=None, max_length=180)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class RefreshRequest(BaseModel):
    refresh_token: str


class LogoutRequest(BaseModel):
    refresh_token: str | None = None


class PasswordResetRequest(BaseModel):
    email: EmailStr


class PasswordResetConfirmRequest(BaseModel):
    token: str
    new_password: str = Field(min_length=8, max_length=128)


@router.post("/register", status_code=201)
def register(payload: RegisterRequest, request: Request, db: Session = Depends(get_db)):
    ip = request.client.host if request.client else ""
    rate_limiter.check(f"register:{ip}", limit=20, window_seconds=60)
    return register_user(
        db,
        email=payload.email,
        password=payload.password,
        full_name=payload.full_name,
        organization_name=payload.organization_name,
        ip_address=ip,
    )


@router.post("/login")
def login(payload: LoginRequest, request: Request, db: Session = Depends(get_db)):
    s = get_settings()
    ip = request.client.host if request.client else ""
    rate_limiter.check(
        f"login:{ip}:{payload.email.lower()}",
        limit=s.rate_limit_login_max,
        window_seconds=s.rate_limit_login_window_seconds,
    )
    return login_user(db, email=payload.email, password=payload.password, ip_address=ip)


@router.post("/refresh")
def refresh(payload: RefreshRequest, db: Session = Depends(get_db)):
    return rotate_refresh_token(db, payload.refresh_token)


@router.post("/logout")
def logout(payload: LogoutRequest, db: Session = Depends(get_db)):
    logout_user(db, payload.refresh_token)
    return {"status": "logged_out"}


@router.post("/password-reset/request")
def password_reset_req(payload: PasswordResetRequest, db: Session = Depends(get_db)):
    raw = request_password_reset(db, payload.email)
    # In development expose token hint only for non-SMTP local testing
    out = {"status": "ok", "message": "If the account exists, a password reset token has been generated."}
    if get_settings().app_env == "development" and raw:
        out["dev_reset_token"] = raw
    return out


@router.post("/password-reset/confirm")
def password_reset_confirm(payload: PasswordResetConfirmRequest, db: Session = Depends(get_db)):
    confirm_password_reset(db, payload.token, payload.new_password)
    return {"status": "password_updated"}


@router.get("/me")
def me(ctx: AuthContext = Depends(get_auth_context), db: Session = Depends(get_db)):
    org = db.get(Organization, ctx.organization_id)
    ws = db.get(Workspace, ctx.workspace_id)
    return {
        "id": str(ctx.user.id),
        "email": ctx.user.email,
        "full_name": ctx.user.full_name,
        "role": ctx.role,
        "permissions": sorted(ctx.permissions),
        "organization_id": str(ctx.organization_id),
        "organization_name": org.name if org else "",
        "workspace_id": str(ctx.workspace_id),
        "workspace_name": ws.name if ws else "",
        "team_ids": [str(t) for t in ctx.team_ids],
    }
