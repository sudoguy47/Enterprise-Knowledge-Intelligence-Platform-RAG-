from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy.orm import Session

from app.models.evaluation_audit import AuditLog
from app.observability.logging import correlation_id_ctx


def record_audit_event(
    db: Session,
    *,
    action: str,
    actor_user_id: uuid.UUID | None = None,
    actor_email: str = "",
    organization_id: uuid.UUID | None = None,
    workspace_id: uuid.UUID | None = None,
    resource_type: str = "",
    resource_id: str = "",
    outcome: str = "success",
    ip_address: str = "",
    details: dict[str, Any] | None = None,
) -> AuditLog:
    entry = AuditLog(
        organization_id=organization_id,
        workspace_id=workspace_id,
        actor_user_id=actor_user_id,
        actor_email=actor_email,
        action=action,
        resource_type=resource_type,
        resource_id=str(resource_id) if resource_id else "",
        outcome=outcome,
        ip_address=ip_address,
        correlation_id=correlation_id_ctx.get() or "",
        details_json=details or {},
    )
    db.add(entry)
    db.flush()
    return entry
