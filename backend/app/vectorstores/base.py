from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any

from app.security.rbac import AccessScope


@dataclass
class VectorRecord:
    chunk_id: str
    vector: list[float]
    organization_id: str
    workspace_id: str
    document_id: str
    version_id: str
    content: str
    payload: dict[str, Any] = field(default_factory=dict)


@dataclass
class VectorSearchHit:
    chunk_id: str
    document_id: str
    version_id: str
    score: float
    content: str
    payload: dict[str, Any] = field(default_factory=dict)
    backend: str = ""


class VectorStore(ABC):
    name: str = "base"

    @abstractmethod
    def upsert(self, records: list[VectorRecord], **kwargs: Any) -> int:
        raise NotImplementedError

    @abstractmethod
    def delete_by_document(self, document_id: str, **kwargs: Any) -> None:
        raise NotImplementedError

    @abstractmethod
    def delete_by_version(self, version_id: str, **kwargs: Any) -> None:
        raise NotImplementedError

    @abstractmethod
    def search(
        self,
        query_vector: list[float],
        scope: AccessScope,
        *,
        top_k: int = 20,
        score_threshold: float | None = None,
        **kwargs: Any,
    ) -> list[VectorSearchHit]:
        raise NotImplementedError

    @abstractmethod
    def health_check(self) -> dict[str, Any]:
        raise NotImplementedError
