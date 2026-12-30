from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.documents import EmbeddingMetadata
from app.models.identity import Permission, Role, RolePermission
from app.security.rbac import ALL_PERMISSIONS, ROLE_DEFAULT_PERMISSIONS


def seed_rbac_and_defaults(db: Session) -> None:
    """Idempotently seed system permissions, roles, and active embedding metadata."""
    perm_map: dict[str, Permission] = {}
    for code, desc in ALL_PERMISSIONS:
        perm = db.scalar(select(Permission).where(Permission.code == code))
        if not perm:
            perm = Permission(code=code, description=desc)
            db.add(perm)
            db.flush()
        perm_map[code] = perm

    for role_name, perm_codes in ROLE_DEFAULT_PERMISSIONS.items():
        role = db.scalar(select(Role).where(Role.name == role_name))
        if not role:
            role = Role(
                name=role_name,
                description=f"System role: {role_name.replace('_', ' ').title()}",
                is_system=True,
            )
            db.add(role)
            db.flush()
        existing = set(
            db.scalars(
                select(RolePermission.permission_id).where(RolePermission.role_id == role.id)
            ).all()
        )
        for code in perm_codes:
            p = perm_map[code]
            if p.id not in existing:
                db.add(RolePermission(role_id=role.id, permission_id=p.id))

    settings = get_settings()
    emb_meta = db.scalar(
        select(EmbeddingMetadata).where(
            EmbeddingMetadata.provider == settings.embedding_provider,
            EmbeddingMetadata.model_name == settings.embedding_model,
            EmbeddingMetadata.model_version == settings.embedding_model_version,
        )
    )
    if not emb_meta:
        emb_meta = EmbeddingMetadata(
            provider=settings.embedding_provider,
            model_name=settings.embedding_model,
            model_version=settings.embedding_model_version,
            dimensions=settings.embedding_dimension,
            normalized=settings.embedding_normalize,
            is_active=True,
        )
        db.add(emb_meta)
    db.commit()
