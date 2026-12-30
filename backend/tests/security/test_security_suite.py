from __future__ import annotations

import uuid

from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.main import app

client = TestClient(app)


def _register_org(label: str) -> tuple[dict, dict[str, str]]:
    email = f"sec-{label}-{uuid.uuid4().hex[:8]}@example.com"
    resp = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": "StrongSecurity!2026",
            "full_name": f"Sec {label}",
            "organization_name": f"SecOrg {label} {uuid.uuid4().hex[:5]}",
        },
    )
    assert resp.status_code == 201, resp.text
    data = resp.json()
    return data, {"Authorization": f"Bearer {data['access_token']}"}


def test_unauthenticated_endpoints_return_401():
    protected = [
        ("GET", "/api/v1/auth/me"),
        ("GET", "/api/v1/documents"),
        ("GET", "/api/v1/collections"),
        ("GET", "/api/v1/ingestion/jobs"),
        ("GET", "/api/v1/conversations"),
        ("GET", "/api/v1/evaluations/datasets"),
        ("GET", "/api/v1/analytics/overview"),
        ("GET", "/api/v1/models"),
        ("GET", "/api/v1/admin/system-status"),
        ("GET", "/api/v1/audit"),
        ("GET", "/api/v1/users"),
        ("GET", "/api/v1/mcp/tools"),
    ]
    for method, path in protected:
        resp = client.request(method, path)
        assert resp.status_code == 401, f"Expected 401 for {method} {path}, got {resp.status_code}"

    # JSON-RPC MCP endpoint also enforces auth
    mcp_resp = client.post("/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
    assert mcp_resp.status_code == 401


def test_malicious_uploads_xxe_traversal_and_spoofed_docx():
    _org, hdr = _register_org("upload")

    # XXE XML payload rejected with 422
    xxe = b'<?xml version="1.0"?><!DOCTYPE foo [<!ENTITY xxe SYSTEM "file:///etc/passwd">]><foo>&xxe;</foo>'
    r_xxe = client.post(
        "/api/v1/documents/upload",
        headers=hdr,
        files={"file": ("xxe.xml", xxe, "application/xml")},
    )
    assert r_xxe.status_code == 422, r_xxe.text

    # Path traversal filename rejected with 422
    r_trav = client.post(
        "/api/v1/documents/upload",
        headers=hdr,
        files={"file": ("../../evil.md", b"# Evil path traversal attempt", "text/markdown")},
    )
    assert r_trav.status_code == 422, r_trav.text

    # Spoofed .docx containing non-ZIP binary rejected with 422
    r_spoof = client.post(
        "/api/v1/documents/upload",
        headers=hdr,
        files={
            "file": (
                "fake.docx",
                b"NOT_A_ZIP_ARCHIVE_BINARY_PAYLOAD_123456",
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            )
        },
    )
    assert r_spoof.status_code == 422, r_spoof.text


def test_cross_tenant_idor_returns_404_and_viewer_privilege_escalation_403():
    org_a, hdr_a = _register_org("idorA")
    _org_b, hdr_b = _register_org("idorB")

    # Tenant A uploads a document and starts a conversation
    up = client.post(
        "/api/v1/documents/upload",
        headers=hdr_a,
        files={"file": ("alpha_secret.txt", b"Alpha tenant proprietary blueprint ZETA-99.", "text/plain")},
        data={"title": "Alpha Blueprint"},
    )
    assert up.status_code == 201, up.text
    doc_id = up.json()["document"]["id"]
    job_id = up.json()["ingestion_job"]["id"]

    chat = client.post(
        "/api/v1/chat/query",
        headers=hdr_a,
        json={"query": "What is ZETA-99?"},
    )
    assert chat.status_code == 200, chat.text
    conv_id = chat.json()["conversation_id"]

    # Tenant B IDOR attempts must all return 404
    assert client.get(f"/api/v1/documents/{doc_id}/chunks", headers=hdr_b).status_code == 404
    assert client.get(f"/api/v1/ingestion/jobs/{job_id}", headers=hdr_b).status_code == 404
    assert client.get(f"/api/v1/conversations/{conv_id}", headers=hdr_b).status_code == 404

    # Create Viewer inside Tenant A
    v_email = f"viewer-{uuid.uuid4().hex[:8]}@example.com"
    cu = client.post(
        "/api/v1/users",
        headers=hdr_a,
        json={"email": v_email, "full_name": "Viewer Sec", "password": "ViewerPassword!2026", "role": "viewer"},
    )
    assert cu.status_code == 201, cu.text
    v_id = cu.json()["id"]
    v_login = client.post("/api/v1/auth/login", json={"email": v_email, "password": "ViewerPassword!2026"})
    assert v_login.status_code == 200
    hdr_v = {"Authorization": f"Bearer {v_login.json()['access_token']}"}

    # Viewer privilege escalation attempts must all return 403
    assert client.patch(f"/api/v1/users/{v_id}/role", headers=hdr_v, json={"role": "org_admin"}).status_code == 403
    assert client.delete(f"/api/v1/documents/{doc_id}", headers=hdr_v).status_code == 403
    assert client.post("/api/v1/models/migrate-embeddings", headers=hdr_v).status_code == 403

    # MCP delete_document without confirm=true rejected even for admin
    mcp_unconfirmed = client.post(
        "/mcp",
        headers=hdr_a,
        json={
            "jsonrpc": "2.0",
            "id": 99,
            "method": "tools/call",
            "params": {"name": "delete_document", "arguments": {"document_id": doc_id, "confirm": False}},
        },
    )
    assert mcp_unconfirmed.status_code == 200
    assert "error" in mcp_unconfirmed.json()
    # Ensure document still exists
    assert client.get(f"/api/v1/documents/{doc_id}", headers=hdr_a).status_code == 200


def test_login_brute_force_rate_limit_triggers_429():
    limit = get_settings().rate_limit_login_max
    victim_email = f"bruteforce-{uuid.uuid4().hex[:8]}@example.com"
    statuses = []
    for _ in range(limit + 3):
        r = client.post(
            "/api/v1/auth/login",
            json={"email": victim_email, "password": "WrongPassword!123"},
        )
        statuses.append(r.status_code)
    assert 429 in statuses, f"Expected 429 rate-limit response after {limit} attempts, got: {statuses[-5:]}"
