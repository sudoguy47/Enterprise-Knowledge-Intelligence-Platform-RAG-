"""Initial enterprise schema with pgvector extension and HNSW index.

Revision ID: 0001_initial_enterprise_schema
Revises:
Create Date: 2026-12-30
"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op
from sqlalchemy import text

from app.core.database import Base
import app.models  # noqa: F401

revision: str = "0001_initial_enterprise_schema"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    bind.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
    Base.metadata.create_all(bind=bind)
    bind.execute(
        text(
            "CREATE INDEX IF NOT EXISTS ix_chunks_embedding_hnsw "
            "ON document_chunks USING hnsw (embedding vector_cosine_ops)"
        )
    )


def downgrade() -> None:
    bind = op.get_bind()
    bind.execute(text("DROP INDEX IF EXISTS ix_chunks_embedding_hnsw"))
    Base.metadata.drop_all(bind=bind)
