"""Seed realistic enterprise demo workspace, users, collections, documents, conversations, and knowledge graph."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from sqlalchemy import select

from app.core.database import session_scope
from app.core.seed import seed_rbac_and_defaults
from app.models.documents import Collection, CollectionDocument, Document
from app.models.identity import Membership, Organization, Role, Team, TeamMembership, User, Workspace
from app.rag.orchestrator import execute_rag_pipeline
from app.security.dependencies import AuthContext, resolve_access_scope
from app.security.passwords import hash_password
from app.security.rbac import role_permissions
from app.services.auth_service import register_user
from app.services.conversation_service import create_conversation, persist_rag_turn
from app.services.document_service import ingest_uploaded_document


def main() -> None:
    ds_path = ROOT / "evaluation" / "datasets" / "enterprise_golden_v1.json"
    raw = json.loads(ds_path.read_text(encoding="utf-8"))

    with session_scope() as db:
        seed_rbac_and_defaults(db)
        admin_email = "admin@acme-enterprise.io"
        admin = db.scalar(select(User).where(User.email == admin_email))
        if not admin:
            register_user(
                db,
                email=admin_email,
                password="AdminPassword!2026",
                full_name="Enterprise Admin",
                organization_name="Acme Enterprise Intelligence",
            )
            admin = db.scalar(select(User).where(User.email == admin_email))

        org = db.scalar(select(Organization).where(Organization.slug == "acme-enterprise-intelligence"))
        ws = db.scalar(select(Workspace).where(Workspace.organization_id == org.id).order_by(Workspace.is_default.desc()))

        # Seed demo editor & viewer accounts
        for em, name, role_name, pwd in [
            ("editor@acme-enterprise.io", "Maya Lin (Editor)", "editor", "EditorPassword!2026"),
            ("viewer@acme-enterprise.io", "Alex Rivera (Viewer)", "viewer", "ViewerPassword!2026"),
        ]:
            if not db.scalar(select(User).where(User.email == em)):
                u = User(email=em, full_name=name, password_hash=hash_password(pwd), is_active=True)
                db.add(u)
                db.flush()
                role = db.scalar(select(Role).where(Role.name == role_name))
                db.add(Membership(user_id=u.id, organization_id=org.id, role_id=role.id))
                db.commit()

        # Seed teams
        for tname, tdesc in [
            ("Security Team", "Information security, ISO-27001, and IAM governance"),
            ("SRE Team", "Reliability engineering, DR drills, and incident response"),
        ]:
            if not db.scalar(select(Team).where(Team.organization_id == org.id, Team.name == tname)):
                t = Team(organization_id=org.id, name=tname, description=tdesc)
                db.add(t)
                db.flush()
                db.add(TeamMembership(team_id=t.id, user_id=admin.id))
                db.commit()

        # Seed collections
        col_map: dict[str, Collection] = {}
        for cname, cdesc, color in [
            ("Security & Compliance", "ISO-27001, SOC 2, encryption, and handling policies", "#E5A93C"),
            ("SRE & Disaster Recovery", "Runbooks, error codes, RTO/RPO, and failover guides", "#3B82F6"),
            ("Architecture & Platform", "RFCs, RAG pipeline design, and MCP specifications", "#10B981"),
            ("Business & Legal", "Financial summaries, MSAs, and vendor SLAs", "#A855F7"),
        ]:
            col = db.scalar(select(Collection).where(Collection.workspace_id == ws.id, Collection.name == cname))
            if not col:
                col = Collection(
                    organization_id=org.id,
                    workspace_id=ws.id,
                    name=cname,
                    description=cdesc,
                    color=color,
                    created_by=admin.id,
                )
                db.add(col)
                db.commit()
            col_map[cname] = col

        ctx = AuthContext(
            user=admin,
            organization_id=org.id,
            workspace_id=ws.id,
            role="org_admin",
            permissions=role_permissions("org_admin"),
            team_ids=[],
        )

        cat_to_col = {
            "security_policy": "Security & Compliance",
            "compliance": "Security & Compliance",
            "runbook": "SRE & Disaster Recovery",
            "architecture": "Architecture & Platform",
            "product_spec": "Architecture & Platform",
            "finance": "Business & Legal",
            "legal_contract": "Business & Legal",
        }

        for d in raw["documents"]:
            existing = db.scalar(
                select(Document).where(
                    Document.workspace_id == ws.id,
                    Document.original_filename == d["filename"],
                    Document.is_deleted.is_(False),
                )
            )
            if not existing:
                existing, _v, _j, _dup = ingest_uploaded_document(
                    db,
                    ctx,
                    filename=d["filename"],
                    data=d["content"].encode("utf-8"),
                    claimed_mime="text/markdown",
                    title=d["title"],
                    category=d["category"],
                    tags=d["tags"],
                    acl_visibility="workspace",
                    chunking_strategy="structure_aware",
                    chunk_size=900,
                    chunk_overlap=140,
                    duplicate_policy="skip",
                    execute_sync=True,
                )
                existing.metadata_json = {**(existing.metadata_json or {}), "doc_key": d["doc_key"]}
                db.commit()
            target_col = col_map.get(cat_to_col.get(d["category"], "Architecture & Platform"))
            if target_col and not db.scalar(
                select(CollectionDocument).where(
                    CollectionDocument.collection_id == target_col.id,
                    CollectionDocument.document_id == existing.id,
                )
            ):
                db.add(CollectionDocument(collection_id=target_col.id, document_id=existing.id))
                db.commit()

        # Seed a sample executive conversation showcasing conflict detection & citations
        from app.models.chat import Conversation
        if not db.scalar(select(Conversation).where(Conversation.workspace_id == ws.id)):
            scope = resolve_access_scope(db, ctx)
            conv = create_conversation(
                db, ctx, title="Log retention policy conflict & ERR-4012", orchestration_mode="baseline"
            )
            for q in [
                "What is the standard application log retention period across policy documents?",
                "How do we remediate error code ERR-4012 in AuthGateway?",
            ]:
                rag = execute_rag_pipeline(db, q, scope, orchestration_mode="baseline")
                persist_rag_turn(db, ctx, conv, user_query=q, rag_response=rag)

        print("Seeded Acme Enterprise Intelligence demo workspace successfully.")
        print("  Admin login:  admin@acme-enterprise.io / AdminPassword!2026")
        print("  Editor login: editor@acme-enterprise.io / EditorPassword!2026")
        print("  Viewer login: viewer@acme-enterprise.io / ViewerPassword!2026")


if __name__ == "__main__":
    main()
