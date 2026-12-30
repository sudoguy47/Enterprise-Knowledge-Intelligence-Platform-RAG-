from __future__ import annotations

from dataclasses import dataclass, field
import hashlib

ROLE_HIERARCHY: dict[str, int] = {
    "viewer": 10,
    "editor": 30,
    "workspace_admin": 60,
    "org_admin": 80,
    "super_admin": 100,
}

ALL_PERMISSIONS: list[tuple[str, str]] = [
    ("documents:read", "Read authorized documents and chunks"),
    ("documents:write", "Upload, edit, replace, and re-index documents"),
    ("documents:delete", "Delete documents and purge indexes"),
    ("collections:write", "Create, edit, and organize collections"),
    ("chat:query", "Query RAG knowledge base and manage own conversations"),
    ("playground:inspect", "Inspect retrieval scores, fusion, prompts, and latency"),
    ("evaluations:read", "View evaluation datasets and benchmark results"),
    ("evaluations:run", "Create evaluation datasets and run benchmarks"),
    ("models:configure", "Configure embedding, reranker, vector store, and LLM providers"),
    ("users:manage", "Manage users, teams, and role assignments"),
    ("orgs:manage", "Manage organization and workspace settings"),
    ("audit:read", "Read security and administrative audit logs"),
    ("mcp:read", "Invoke read-only MCP tools"),
    ("mcp:write", "Invoke mutating MCP tools"),
]

ROLE_DEFAULT_PERMISSIONS: dict[str, list[str]] = {
    "viewer": [
        "documents:read",
        "chat:query",
        "evaluations:read",
        "mcp:read",
    ],
    "editor": [
        "documents:read",
        "documents:write",
        "collections:write",
        "chat:query",
        "playground:inspect",
        "evaluations:read",
        "evaluations:run",
        "mcp:read",
        "mcp:write",
    ],
    "workspace_admin": [
        "documents:read",
        "documents:write",
        "documents:delete",
        "collections:write",
        "chat:query",
        "playground:inspect",
        "evaluations:read",
        "evaluations:run",
        "users:manage",
        "audit:read",
        "mcp:read",
        "mcp:write",
    ],
    "org_admin": [
        "documents:read",
        "documents:write",
        "documents:delete",
        "collections:write",
        "chat:query",
        "playground:inspect",
        "evaluations:read",
        "evaluations:run",
        "models:configure",
        "users:manage",
        "orgs:manage",
        "audit:read",
        "mcp:read",
        "mcp:write",
    ],
    "super_admin": [perm for perm, _ in ALL_PERMISSIONS],
}


def has_role_at_least(user_role: str, required_role: str) -> bool:
    return ROLE_HIERARCHY.get(user_role, 0) >= ROLE_HIERARCHY.get(required_role, 999)


def role_permissions(role_name: str) -> set[str]:
    return set(ROLE_DEFAULT_PERMISSIONS.get(role_name, []))


@dataclass(frozen=True)
class AccessScope:
    """Pre-computed tenant and document ACL scope enforced BEFORE retrieval."""

    organization_id: str
    workspace_id: str
    user_id: str
    role: str
    team_ids: tuple[str, ...] = ()
    allowed_document_ids: tuple[str, ...] = ()
    collection_ids: tuple[str, ...] | None = None
    restrict_all_docs: bool = False
    extra_permissions: frozenset[str] = field(default_factory=frozenset)

    @property
    def is_admin(self) -> bool:
        return self.role in {"super_admin", "org_admin", "workspace_admin"}

    @property
    def acl_hash(self) -> str:
        """Deterministic hash used to isolate Redis caches per effective ACL scope."""
        raw = "|".join(
            [
                self.organization_id,
                self.workspace_id,
                self.user_id,
                self.role,
                ",".join(sorted(self.allowed_document_ids)),
                ",".join(sorted(self.collection_ids)) if self.collection_ids else "*",
                "1" if self.restrict_all_docs else "0",
            ]
        )
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:20]
