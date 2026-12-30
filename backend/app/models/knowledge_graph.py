from __future__ import annotations

import uuid

from sqlalchemy import Float, ForeignKey, Index, Integer, JSON, String, Text, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.base import TimestampMixin, UUIDPrimaryKeyMixin


class KGEntity(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "kg_entities"
    __table_args__ = (
        UniqueConstraint("workspace_id", "canonical_name", "entity_type", name="uq_kg_entity"),
        Index("ix_kg_entities_ws_name", "workspace_id", "canonical_name"),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    workspace_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(220), nullable=False)
    canonical_name: Mapped[str] = mapped_column(String(220), nullable=False)
    entity_type: Mapped[str] = mapped_column(String(64), default="CONCEPT", nullable=False)
    aliases: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    mention_count: Mapped[int] = mapped_column(Integer, default=1, nullable=False)


class KGRelationship(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "kg_relationships"
    __table_args__ = (
        Index("ix_kg_rel_ws_src_tgt", "workspace_id", "source_entity_id", "target_entity_id"),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    workspace_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True
    )
    source_entity_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("kg_entities.id", ondelete="CASCADE"), nullable=False, index=True
    )
    target_entity_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("kg_entities.id", ondelete="CASCADE"), nullable=False, index=True
    )
    relation_type: Mapped[str] = mapped_column(String(64), nullable=False)
    document_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("documents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    chunk_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("document_chunks.id", ondelete="CASCADE"), nullable=True
    )
    evidence_text: Mapped[str] = mapped_column(Text, default="", nullable=False)
    confidence: Mapped[float] = mapped_column(Float, default=0.7, nullable=False)


class KGEntityMention(Base, UUIDPrimaryKeyMixin):
    __tablename__ = "kg_entity_mentions"
    __table_args__ = (
        Index("ix_kg_mention_doc_chunk", "document_id", "chunk_id"),
    )

    entity_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("kg_entities.id", ondelete="CASCADE"), nullable=False, index=True
    )
    document_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("documents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    chunk_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("document_chunks.id", ondelete="CASCADE"), nullable=False, index=True
    )
    surface_form: Mapped[str] = mapped_column(String(220), nullable=False)
