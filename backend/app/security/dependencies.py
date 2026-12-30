from __future__ import annotations

import uuid
from dataclasses import dataclass

from fastapi import Depends, Header, Query, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import and_, or_, select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.exceptions import AuthenticationError, AuthorizationError
from app.models.documents import CollectionDocument, Document, DocumentACL
from app.models.identity import Membership, Role, TeamMembership, User, Workspace
from app.security.rbac import AccessScope, has_role_at_least, role_permissions
from app.security.tokens import decode_access_token

bearer_scheme = HTTPBearer(auto_error=False)


@dataclass
class AuthContext:
    user: User
    organization_id: uuid.UUID
    workspace_id: uuid.UUID
    role: str
    permissions: set[str]
    team_ids: list[uuid.UUID]


def _extract_token(
    credentials: HTTPAuthorizationCredentials | None,
    query_token: str | None = None,
) -> str:
    if credentials and credentials.scheme.lower() == "bearer" and credentials.credentials:
        return credentials.credentials
    if query_token:
        return query_token
    raise AuthenticationError("Missing bearer token")


def get_auth_context(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    x_workspace_id: str | None = Header(default=None, alias="X-Workspace-ID"),
    token_param: str | None = Query(default=None, alias="access_token"),
    db: Session = Depends(get_db),
) -> AuthContext:
    raw_token = _extract_token(credentials, token_param)
    payload = decode_access_token(raw_token)
    try:
        user_id = uuid.UUID(str(payload["sub"]))
    except ValueError as exc:
        raise AuthenticationError("Invalid user identifier in token") from exc

    user = db.get(User, user_id)
    if not user or not user.is_active:
        raise AuthenticationError("User account is inactive or missing")

    org_id_str = payload.get("org_id")
    ws_id_str = x_workspace_id or payload.get("workspace_id")

    membership_stmt = (
        select(Membership, Role)
        .join(Role, Membership.role_id == Role.id)
        .where(Membership.user_id == user.id)
    )
    if org_id_str:
        try:
            org_uuid = uuid.UUID(str(org_id_str))
            membership_stmt = membership_stmt.where(Membership.organization_id == org_uuid)
        except ValueError as exc:
            raise AuthenticationError("Invalid organization identifier") from exc

    rows = db.execute(membership_stmt).all()
    if not rows:
        if user.is_superuser:
            # Fallback for superuser inspecting arbitrary org
            raise AuthorizationError("No active organization membership for user")
        raise AuthorizationError("User has no membership in the requested organization")

    # Select highest-privilege applicable membership for this organization
    best_membership, best_role = max(
        rows,
        key=lambda pair: {"viewer": 10, "editor": 30, "workspace_admin": 60, "org_admin": 80, "super_admin": 100}.get(
            pair[1].name, 0
        ),
    )
    org_id = best_membership.organization_id
    role_name = "super_admin" if user.is_superuser else best_role.name

    workspace: Workspace | None = None
    if ws_id_str:
        try:
            ws_uuid = uuid.UUID(str(ws_id_str))
        except ValueError as exc:
            raise AuthorizationError("Invalid workspace identifier") from exc
        workspace = db.scalar(
            select(Workspace).where(
                Workspace.id == ws_uuid, Workspace.organization_id == org_id
            )
        )
        if not workspace:
            raise AuthorizationError("Workspace does not belong to user organization")
    else:
        workspace = db.scalar(
            select(Workspace)
            .where(Workspace.organization_id == org_id)
            .order_by(Workspace.is_default.desc(), Workspace.created_at.asc())
        )
        if not workspace:
            raise AuthorizationError("Organization has no workspace")

    team_ids = list(
        db.scalars(select(TeamMembership.team_id).where(TeamMembership.user_id == user.id)).all()
    )
    perms = role_permissions(role_name)
    request.state.user_id = str(user.id)
    request.state.organization_id = str(org_id)
    request.state.workspace_id = str(workspace.id)
    return AuthContext(
        user=user,
        organization_id=org_id,
        workspace_id=workspace.id,
        role=role_name,
        permissions=perms,
        team_ids=team_ids,
    )


def require_role(minimum_role: str):
    def _dep(ctx: AuthContext = Depends(get_auth_context)) -> AuthContext:
        if not has_role_at_least(ctx.role, minimum_role):
            raise AuthorizationError(f"Requires role '{minimum_role}' or higher")
        return ctx

    return _dep


def require_permission(permission: str):
    def _dep(ctx: AuthContext = Depends(get_auth_context)) -> AuthContext:
        if permission not in ctx.permissions and ctx.role != "super_admin":
            raise AuthorizationError(f"Missing required permission '{permission}'")
        return ctx

    return _dep


def resolve_access_scope(
    db: Session,
    ctx: AuthContext,
    collection_ids: list[str] | None = None,
    document_ids: list[str] | None = None,
) -> AccessScope:
    """Resolve the EXACT set of authorized document IDs BEFORE retrieval."""
    stmt = select(Document.id).where(
        Document.organization_id == ctx.organization_id,
        Document.workspace_id == ctx.workspace_id,
        Document.is_deleted.is_(False),
    )

    if collection_ids:
        valid_col_uuids = []
        for cid in collection_ids:
            try:
                valid_col_uuids.append(uuid.UUID(str(cid)))
            except ValueError:
                continue
        if not valid_col_uuids:
            return AccessScope(
                organization_id=str(ctx.organization_id),
                workspace_id=str(ctx.workspace_id),
                user_id=str(ctx.user.id),
                role=ctx.role,
                team_ids=tuple(str(t) for t in ctx.team_ids),
                allowed_document_ids=(),
                collection_ids=tuple(collection_ids),
                restrict_all_docs=True,
            )
        col_doc_subq = select(CollectionDocument.document_id).where(
            CollectionDocument.collection_id.in_(valid_col_uuids)
        )
        stmt = stmt.where(Document.id.in_(col_doc_subq))

    if document_ids:
        valid_doc_uuids = []
        for did in document_ids:
            try:
                valid_doc_uuids.append(uuid.UUID(str(did)))
            except ValueError:
                continue
        if not valid_doc_uuids:
            return AccessScope(
                organization_id=str(ctx.organization_id),
                workspace_id=str(ctx.workspace_id),
                user_id=str(ctx.user.id),
                role=ctx.role,
                team_ids=tuple(str(t) for t in ctx.team_ids),
                allowed_document_ids=(),
                restrict_all_docs=True,
            )
        stmt = stmt.where(Document.id.in_(valid_doc_uuids))

    # Non-admins must pass document-level ACL checks strictly BEFORE retrieval.
    if ctx.role not in {"super_admin", "org_admin", "workspace_admin"}:
        acl_predicates = [
            and_(DocumentACL.principal_type == "user", DocumentACL.principal_id == str(ctx.user.id)),
            and_(DocumentACL.principal_type == "role", DocumentACL.principal_id == ctx.role),
        ]
        if ctx.team_ids:
            acl_predicates.append(
                and_(
                    DocumentACL.principal_type == "team",
                    DocumentACL.principal_id.in_([str(t) for t in ctx.team_ids]),
                )
            )
        acl_doc_subq = select(DocumentACL.document_id).where(or_(*acl_predicates))
        stmt = stmt.where(
            or_(
                Document.acl_visibility == "workspace",
                Document.owner_id == ctx.user.id,
                and_(Document.acl_visibility == "restricted", Document.id.in_(acl_doc_subq)),
            )
        )

    allowed_ids = tuple(str(doc_id) for doc_id in db.scalars(stmt).all())
    return AccessScope(
        organization_id=str(ctx.organization_id),
        workspace_id=str(ctx.workspace_id),
        user_id=str(ctx.user.id),
        role=ctx.role,
        team_ids=tuple(str(t) for t in ctx.team_ids),
        allowed_document_ids=allowed_ids,
        collection_ids=tuple(collection_ids) if collection_ids else None,
        restrict_all_docs=len(allowed_ids) == 0,
    )


def assert_document_access(db: Session, ctx: AuthContext, document: Document, require_write: bool = False) -> None:
    if document.is_deleted or document.organization_id != ctx.organization_id or document.workspace_id != ctx.workspace_id:
        from app.core.exceptions import NotFoundError
        raise NotFoundError("Document not found")

    if ctx.role in {"super_admin", "org_admin", "workspace_admin"}:
        return

    if require_write:
        if "documents:write" not in ctx.permissions:
            raise AuthorizationError("Write permission required for this document")

    if document.owner_id == ctx.user.id or document.acl_visibility == "workspace":
        return

    if document.acl_visibility == "owner_only":
        raise AuthorizationError("Document access restricted to owner")

    # restricted ACL check
    acl_rows = db.scalars(
        select(DocumentACL).where(DocumentACL.document_id == document.id)
    ).all()
    team_strs = {str(t) for t in ctx.team_ids}
    for acl in acl_rows:
        if acl.principal_type == "user" and acl.principal_id == str(ctx.user.id):
            if not require_write or acl.access_level in {"write", "admin"}:
                return
        if acl.principal_type == "role" and acl.principal_id == ctx.role:
            if not require_write or acl.access_level in {"write", "admin"}:
                return
        if acl.principal_type == "team" and acl.principal_id in team_strs:
            if not require_write or acl.access_level in {"write", "admin"}:
                return
    raise AuthorizationError("You do not have permission to access this document")
