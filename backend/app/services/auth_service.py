from __future__ import annotations

import re
import uuid
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import AuthenticationError, ConflictError, NotFoundError
from app.models.identity import (
    Membership,
    Organization,
    PasswordResetToken,
    RefreshToken,
    Role,
    User,
    Workspace,
)
from app.security.audit import record_audit_event
from app.security.passwords import hash_password, verify_password
from app.security.tokens import (
    create_access_token,
    create_refresh_token,
    create_reset_token,
    hash_token,
)


def _slugify(name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    return slug[:80] or "org"


def register_user(
    db: Session,
    *,
    email: str,
    password: str,
    full_name: str,
    organization_name: str | None = None,
    ip_address: str = "",
) -> dict:
    clean_email = email.strip().lower()
    if db.scalar(select(User).where(User.email == clean_email)):
        raise ConflictError("An account with this email already exists", code="email_exists")

    user = User(
        email=clean_email,
        full_name=full_name.strip(),
        password_hash=hash_password(password),
        is_active=True,
        is_superuser=False,
    )
    db.add(user)
    db.flush()

    org_name = (organization_name or f"{full_name.strip()}'s Organization").strip()
    base_slug = _slugify(org_name)
    slug = base_slug
    counter = 1
    while db.scalar(select(Organization).where(Organization.slug == slug)):
        counter += 1
        slug = f"{base_slug}-{counter}"

    org = Organization(name=org_name, slug=slug, is_active=True)
    db.add(org)
    db.flush()

    ws = Workspace(
        organization_id=org.id,
        name="Default Workspace",
        slug="default",
        description="Primary enterprise knowledge workspace",
        is_default=True,
    )
    db.add(ws)
    db.flush()

    role = db.scalar(select(Role).where(Role.name == "org_admin"))
    if not role:
        from app.core.seed import seed_rbac_and_defaults
        seed_rbac_and_defaults(db)
        role = db.scalar(select(Role).where(Role.name == "org_admin"))

    membership = Membership(
        user_id=user.id,
        organization_id=org.id,
        workspace_id=None,
        role_id=role.id,
    )
    db.add(membership)
    db.flush()

    tokens = _issue_token_pair(db, user, org.id, ws.id, "org_admin")
    record_audit_event(
        db,
        action="auth.register",
        actor_user_id=user.id,
        actor_email=user.email,
        organization_id=org.id,
        workspace_id=ws.id,
        resource_type="user",
        resource_id=str(user.id),
        ip_address=ip_address,
        details={"organization": org.name},
    )
    db.commit()
    return {
        **tokens,
        "user": {
            "id": str(user.id),
            "email": user.email,
            "full_name": user.full_name,
            "role": "org_admin",
            "organization_id": str(org.id),
            "organization_name": org.name,
            "workspace_id": str(ws.id),
            "workspace_name": ws.name,
        },
    }


def _issue_token_pair(
    db: Session,
    user: User,
    org_id: uuid.UUID,
    ws_id: uuid.UUID,
    role_name: str,
    family_id: str | None = None,
) -> dict:
    access_tok, access_exp = create_access_token(
        user_id=str(user.id),
        email=user.email,
        org_id=str(org_id),
        workspace_id=str(ws_id),
        role=role_name,
    )
    raw_ref, ref_hash, jti, ref_exp = create_refresh_token()
    fam = family_id or str(uuid.uuid4())
    db.add(
        RefreshToken(
            user_id=user.id,
            jti=jti,
            family_id=fam,
            token_hash=ref_hash,
            expires_at=ref_exp,
        )
    )
    db.flush()
    return {
        "access_token": access_tok,
        "refresh_token": raw_ref,
        "token_type": "bearer",
        "expires_at": access_exp.isoformat(),
    }


def login_user(
    db: Session, *, email: str, password: str, ip_address: str = ""
) -> dict:
    clean_email = email.strip().lower()
    user = db.scalar(select(User).where(User.email == clean_email))
    if not user or not verify_password(password, user.password_hash):
        record_audit_event(
            db,
            action="auth.login_failed",
            actor_email=clean_email,
            outcome="failure",
            ip_address=ip_address,
            details={"reason": "invalid_credentials"},
        )
        db.commit()
        raise AuthenticationError("Invalid email or password", code="invalid_credentials")

    if not user.is_active:
        raise AuthenticationError("Account is disabled", code="account_disabled")

    membership_row = db.execute(
        select(Membership, Role, Organization)
        .join(Role, Membership.role_id == Role.id)
        .join(Organization, Membership.organization_id == Organization.id)
        .where(Membership.user_id == user.id)
    ).first()
    if not membership_row:
        raise AuthenticationError("User has no active organization membership")

    membership, role, org = membership_row
    ws = db.scalar(
        select(Workspace)
        .where(Workspace.organization_id == org.id)
        .order_by(Workspace.is_default.desc(), Workspace.created_at.asc())
    )
    if not ws:
        raise AuthenticationError("Organization has no active workspace")

    role_name = "super_admin" if user.is_superuser else role.name
    user.last_login_at = datetime.now(timezone.utc)
    tokens = _issue_token_pair(db, user, org.id, ws.id, role_name)
    record_audit_event(
        db,
        action="auth.login",
        actor_user_id=user.id,
        actor_email=user.email,
        organization_id=org.id,
        workspace_id=ws.id,
        resource_type="user",
        resource_id=str(user.id),
        ip_address=ip_address,
    )
    db.commit()
    return {
        **tokens,
        "user": {
            "id": str(user.id),
            "email": user.email,
            "full_name": user.full_name,
            "role": role_name,
            "organization_id": str(org.id),
            "organization_name": org.name,
            "workspace_id": str(ws.id),
            "workspace_name": ws.name,
        },
    }


def rotate_refresh_token(db: Session, raw_refresh_token: str) -> dict:
    tok_hash = hash_token(raw_refresh_token)
    rt = db.scalar(select(RefreshToken).where(RefreshToken.token_hash == tok_hash))
    if not rt:
        raise AuthenticationError("Invalid refresh token", code="invalid_refresh_token")

    # Reuse detection: if an already-revoked token is replayed, revoke entire family!
    if rt.revoked_at is not None:
        family_tokens = db.scalars(
            select(RefreshToken).where(RefreshToken.family_id == rt.family_id)
        ).all()
        now = datetime.now(timezone.utc)
        for ft in family_tokens:
            if ft.revoked_at is None:
                ft.revoked_at = now
        db.commit()
        raise AuthenticationError(
            "Refresh token reuse detected; session family revoked",
            code="token_reuse_detected",
        )

    exp = rt.expires_at
    if exp.tzinfo is None:
        exp = exp.replace(tzinfo=timezone.utc)
    if exp < datetime.now(timezone.utc):
        raise AuthenticationError("Refresh token expired", code="refresh_token_expired")

    user = db.get(User, rt.user_id)
    if not user or not user.is_active:
        raise AuthenticationError("Account unavailable")

    row = db.execute(
        select(Membership, Role, Organization)
        .join(Role, Membership.role_id == Role.id)
        .join(Organization, Membership.organization_id == Organization.id)
        .where(Membership.user_id == user.id)
    ).first()
    if not row:
        raise AuthenticationError("Membership not found")
    membership, role, org = row
    ws = db.scalar(
        select(Workspace)
        .where(Workspace.organization_id == org.id)
        .order_by(Workspace.is_default.desc())
    )
    role_name = "super_admin" if user.is_superuser else role.name
    rt.revoked_at = datetime.now(timezone.utc)
    new_pair = _issue_token_pair(db, user, org.id, ws.id, role_name, family_id=rt.family_id)
    new_rt = db.scalar(select(RefreshToken).where(RefreshToken.token_hash == hash_token(new_pair["refresh_token"])))
    if new_rt:
        rt.replaced_by_jti = new_rt.jti
    db.commit()
    return new_pair


def logout_user(db: Session, raw_refresh_token: str | None) -> None:
    if not raw_refresh_token:
        return
    rt = db.scalar(select(RefreshToken).where(RefreshToken.token_hash == hash_token(raw_refresh_token)))
    if rt and rt.revoked_at is None:
        rt.revoked_at = datetime.now(timezone.utc)
        db.commit()


def request_password_reset(db: Session, email: str) -> str | None:
    user = db.scalar(select(User).where(User.email == email.strip().lower()))
    if not user:
        return None
    raw, tok_hash, exp = create_reset_token()
    db.add(PasswordResetToken(user_id=user.id, token_hash=tok_hash, expires_at=exp))
    record_audit_event(
        db,
        action="auth.password_reset_requested",
        actor_user_id=user.id,
        actor_email=user.email,
        resource_type="user",
        resource_id=str(user.id),
    )
    db.commit()
    return raw


def confirm_password_reset(db: Session, raw_token: str, new_password: str) -> None:
    tok_hash = hash_token(raw_token)
    rec = db.scalar(select(PasswordResetToken).where(PasswordResetToken.token_hash == tok_hash))
    if not rec or rec.used_at is not None:
        raise AuthenticationError("Invalid or used password reset token")
    exp = rec.expires_at
    if exp.tzinfo is None:
        exp = exp.replace(tzinfo=timezone.utc)
    if exp < datetime.now(timezone.utc):
        raise AuthenticationError("Password reset token expired")
    user = db.get(User, rec.user_id)
    if not user:
        raise NotFoundError("User not found")
    user.password_hash = hash_password(new_password)
    rec.used_at = datetime.now(timezone.utc)
    # Revoke active refresh tokens after password reset
    for rt in db.scalars(select(RefreshToken).where(RefreshToken.user_id == user.id)).all():
        rt.revoked_at = datetime.now(timezone.utc)
    db.commit()
