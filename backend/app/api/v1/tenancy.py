from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.exceptions import ConflictError, NotFoundError
from app.models.identity import (
    Membership,
    Organization,
    Role,
    Team,
    TeamMembership,
    User,
    Workspace,
)
from app.security.audit import record_audit_event
from app.security.dependencies import AuthContext, get_auth_context, require_permission
from app.security.passwords import hash_password

users_router = APIRouter(prefix="/users", tags=["users"])
orgs_router = APIRouter(prefix="/organizations", tags=["organizations"])
workspaces_router = APIRouter(prefix="/workspaces", tags=["workspaces"])


class CreateUserRequest(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=2, max_length=180)
    password: str = Field(min_length=8, max_length=128)
    role: str = "viewer"


class UpdateUserRoleRequest(BaseModel):
    role: str


class CreateTeamRequest(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    description: str = ""


class AddTeamMemberRequest(BaseModel):
    user_id: str


class CreateWorkspaceRequest(BaseModel):
    name: str = Field(min_length=2, max_length=180)
    slug: str | None = None
    description: str = ""


class UpdateOrgRequest(BaseModel):
    name: str | None = None
    settings_json: dict | None = None


@users_router.get("")
def list_users(
    ctx: AuthContext = Depends(require_permission("users:manage")),
    db: Session = Depends(get_db),
):
    rows = db.execute(
        select(User, Role)
        .join(Membership, Membership.user_id == User.id)
        .join(Role, Membership.role_id == Role.id)
        .where(Membership.organization_id == ctx.organization_id)
    ).all()
    return {
        "items": [
            {
                "id": str(u.id),
                "email": u.email,
                "full_name": u.full_name,
                "role": r.name,
                "is_active": u.is_active,
                "last_login_at": u.last_login_at.isoformat() if u.last_login_at else None,
            }
            for u, r in rows
        ],
        "total": len(rows),
    }


@users_router.post("", status_code=201)
def create_org_user(
    payload: CreateUserRequest,
    ctx: AuthContext = Depends(require_permission("users:manage")),
    db: Session = Depends(get_db),
):
    role = db.scalar(select(Role).where(Role.name == payload.role))
    if not role:
        raise NotFoundError(f"Role '{payload.role}' does not exist")
    if payload.role == "super_admin" and ctx.role != "super_admin":
        from app.core.exceptions import AuthorizationError
        raise AuthorizationError("Cannot grant super_admin role")

    clean_email = payload.email.strip().lower()
    if db.scalar(select(User).where(User.email == clean_email)):
        raise ConflictError("Email already exists")

    user = User(
        email=clean_email,
        full_name=payload.full_name.strip(),
        password_hash=hash_password(payload.password),
        is_active=True,
    )
    db.add(user)
    db.flush()
    db.add(Membership(user_id=user.id, organization_id=ctx.organization_id, role_id=role.id))
    record_audit_event(
        db,
        action="user.created",
        actor_user_id=ctx.user.id,
        actor_email=ctx.user.email,
        organization_id=ctx.organization_id,
        resource_type="user",
        resource_id=str(user.id),
        details={"email": user.email, "role": role.name},
    )
    db.commit()
    return {"id": str(user.id), "email": user.email, "full_name": user.full_name, "role": role.name}


@users_router.patch("/{user_id}/role")
def update_user_role(
    user_id: str,
    payload: UpdateUserRoleRequest,
    ctx: AuthContext = Depends(require_permission("users:manage")),
    db: Session = Depends(get_db),
):
    target_id = uuid.UUID(user_id)
    role = db.scalar(select(Role).where(Role.name == payload.role))
    if not role:
        raise NotFoundError("Role not found")
    if payload.role == "super_admin" and ctx.role != "super_admin":
        from app.core.exceptions import AuthorizationError
        raise AuthorizationError("Only super_admin can assign super_admin role")
    mem = db.scalar(
        select(Membership).where(
            Membership.user_id == target_id,
            Membership.organization_id == ctx.organization_id,
        )
    )
    if not mem:
        raise NotFoundError("User membership not found in organization")
    mem.role_id = role.id
    record_audit_event(
        db,
        action="user.role_updated",
        actor_user_id=ctx.user.id,
        actor_email=ctx.user.email,
        organization_id=ctx.organization_id,
        resource_type="user",
        resource_id=user_id,
        details={"new_role": role.name},
    )
    db.commit()
    return {"user_id": user_id, "role": role.name}


@orgs_router.get("/current")
def get_current_org(ctx: AuthContext = Depends(get_auth_context), db: Session = Depends(get_db)):
    org = db.get(Organization, ctx.organization_id)
    if not org:
        raise NotFoundError("Organization not found")
    teams = db.scalars(select(Team).where(Team.organization_id == org.id)).all()
    return {
        "id": str(org.id),
        "name": org.name,
        "slug": org.slug,
        "is_active": org.is_active,
        "settings_json": org.settings_json,
        "teams": [{"id": str(t.id), "name": t.name, "description": t.description} for t in teams],
        "created_at": org.created_at.isoformat(),
    }


@orgs_router.patch("/current")
def update_current_org(
    payload: UpdateOrgRequest,
    ctx: AuthContext = Depends(require_permission("orgs:manage")),
    db: Session = Depends(get_db),
):
    org = db.get(Organization, ctx.organization_id)
    if not org:
        raise NotFoundError("Organization not found")
    if payload.name:
        org.name = payload.name.strip()[:180]
    if payload.settings_json is not None:
        org.settings_json = payload.settings_json
    record_audit_event(
        db,
        action="organization.updated",
        actor_user_id=ctx.user.id,
        actor_email=ctx.user.email,
        organization_id=org.id,
        resource_type="organization",
        resource_id=str(org.id),
    )
    db.commit()
    return {"id": str(org.id), "name": org.name, "settings_json": org.settings_json}


@orgs_router.post("/teams", status_code=201)
def create_team(
    payload: CreateTeamRequest,
    ctx: AuthContext = Depends(require_permission("users:manage")),
    db: Session = Depends(get_db),
):
    team = Team(
        organization_id=ctx.organization_id,
        name=payload.name.strip(),
        description=payload.description.strip(),
    )
    db.add(team)
    db.commit()
    db.refresh(team)
    return {"id": str(team.id), "name": team.name, "description": team.description}


@orgs_router.post("/teams/{team_id}/members")
def add_team_member(
    team_id: str,
    payload: AddTeamMemberRequest,
    ctx: AuthContext = Depends(require_permission("users:manage")),
    db: Session = Depends(get_db),
):
    t_uuid = uuid.UUID(team_id)
    u_uuid = uuid.UUID(payload.user_id)
    team = db.scalar(select(Team).where(Team.id == t_uuid, Team.organization_id == ctx.organization_id))
    if not team:
        raise NotFoundError("Team not found")
    exists = db.scalar(
        select(TeamMembership).where(TeamMembership.team_id == t_uuid, TeamMembership.user_id == u_uuid)
    )
    if not exists:
        db.add(TeamMembership(team_id=t_uuid, user_id=u_uuid))
        db.commit()
    return {"status": "added", "team_id": team_id, "user_id": payload.user_id}


@workspaces_router.get("")
def list_workspaces(ctx: AuthContext = Depends(get_auth_context), db: Session = Depends(get_db)):
    ws_list = db.scalars(
        select(Workspace).where(Workspace.organization_id == ctx.organization_id).order_by(Workspace.created_at.asc())
    ).all()
    return {
        "items": [
            {
                "id": str(w.id),
                "name": w.name,
                "slug": w.slug,
                "description": w.description,
                "is_default": w.is_default,
                "is_active": w.id == ctx.workspace_id,
                "created_at": w.created_at.isoformat(),
            }
            for w in ws_list
        ]
    }


@workspaces_router.post("", status_code=201)
def create_workspace(
    payload: CreateWorkspaceRequest,
    ctx: AuthContext = Depends(require_permission("orgs:manage")),
    db: Session = Depends(get_db),
):
    import re
    slug = (payload.slug or re.sub(r"[^a-z0-9]+", "-", payload.name.lower()).strip("-"))[:80] or "ws"
    if db.scalar(select(Workspace).where(Workspace.organization_id == ctx.organization_id, Workspace.slug == slug)):
        raise ConflictError("Workspace slug already exists")
    ws = Workspace(
        organization_id=ctx.organization_id,
        name=payload.name.strip(),
        slug=slug,
        description=payload.description.strip(),
    )
    db.add(ws)
    db.commit()
    db.refresh(ws)
    return {"id": str(ws.id), "name": ws.name, "slug": ws.slug, "description": ws.description}
