from __future__ import annotations

import io
import json
import uuid

import fitz
from docx import Document as DocxDoc
from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def _make_table_pdf() -> bytes:
    doc = fitz.open()
    page = doc.new_page()
    page.insert_text((60, 60), "Service Tier SLA Table", fontsize=16)
    page.insert_text((60, 100), "Tier-1 PaymentAPI uptime SLA is 99.99% with 15 minute RTO.", fontsize=11)
    page.insert_text((60, 125), "Tier-2 AnalyticsAPI uptime SLA is 99.90% with 60 minute RTO.", fontsize=11)
    page.insert_text((60, 155), "Failover runbook is maintained by SRE Team Lead.", fontsize=11)
    data = doc.tobytes()
    doc.close()
    return data


def _make_docx_bytes() -> bytes:
    d = DocxDoc()
    d.add_heading("Onboarding Security Guide", level=1)
    d.add_paragraph("All engineers complete hardware MFA setup within 24 hours of onboarding.")
    tbl = d.add_table(rows=2, cols=2)
    tbl.cell(0, 0).text = "Role"
    tbl.cell(0, 1).text = "AccessReview"
    tbl.cell(1, 0).text = "Admin"
    tbl.cell(1, 1).text = "Quarterly"
    buf = io.BytesIO()
    d.save(buf)
    return buf.getvalue()


def test_full_end_to_end_enterprise_workflow():
    email = f"e2e-{uuid.uuid4().hex[:8]}@example.com"
    orig_pwd = "InitialPassword!2026"
    new_pwd = "RotatedPassword!2026"

    # 1. Register user + organization
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": orig_pwd,
            "full_name": "E2E Engineer",
            "organization_name": f"E2E Corp {uuid.uuid4().hex[:5]}",
        },
    )
    assert reg.status_code == 201, reg.text

    # 2. Password reset request & confirm -> login with new password
    reset_req = client.post("/api/v1/auth/password-reset/request", json={"email": email})
    assert reset_req.status_code == 200
    reset_token = reset_req.json().get("dev_reset_token")
    assert reset_token, "Expected dev_reset_token in development mode"

    reset_ok = client.post(
        "/api/v1/auth/password-reset/confirm",
        json={"token": reset_token, "new_password": new_pwd},
    )
    assert reset_ok.status_code == 200

    assert client.post("/api/v1/auth/login", json={"email": email, "password": orig_pwd}).status_code == 401
    login = client.post("/api/v1/auth/login", json={"email": email, "password": new_pwd})
    assert login.status_code == 200, login.text
    hdr = {"Authorization": f"Bearer {login.json()['access_token']}"}

    # 3. Create collection
    col = client.post(
        "/api/v1/collections",
        headers=hdr,
        json={"name": "Engineering Core", "description": "E2E test collection", "color": "#10B981"},
    )
    assert col.status_code == 201, col.text
    col_id = col.json()["id"]

    # 4. Upload PDF + DOCX + CSV + JSON
    uploads = [
        ("sla_tiers.pdf", _make_table_pdf(), "application/pdf", "SLA Tiers", "runbook"),
        ("onboarding.docx", _make_docx_bytes(), "application/vnd.openxmlformats-officedocument.wordprocessingml.document", "Onboarding Security", "security_policy"),
        ("costs.csv", b"service,monthly_usd,region\nVectorCluster,4200,us-east-1\nAuthGateway,1800,us-east-1", "text/csv", "Monthly Costs", "finance"),
        ("config.json", json.dumps({"gateway": {"token_ttl_min": 30, "tls_version": "1.3"}}).encode(), "application/json", "Gateway Config", "architecture"),
    ]
    doc_ids = []
    for fname, blob, mime, title, cat in uploads:
        up = client.post(
            "/api/v1/documents/upload",
            headers=hdr,
            files={"file": (fname, blob, mime)},
            data={"title": title, "category": cat},
        )
        assert up.status_code == 201, f"Upload failed for {fname}: {up.text}"
        doc_ids.append(up.json()["document"]["id"])

    # Assign PDF and DOCX into collection (leaving CSV & JSON outside)
    for did in doc_ids[:2]:
        assign = client.post(
            f"/api/v1/collections/{col_id}/documents",
            headers=hdr,
            json={"document_id": did},
        )
        assert assign.status_code == 200

    # 5. Collection-scoped hybrid search must NOT pull unassigned CSV document
    scoped_search = client.post(
        "/api/v1/search",
        headers=hdr,
        json={"query": "PaymentAPI uptime SLA", "collection_ids": [col_id], "mode": "hybrid", "rerank": True},
    )
    assert scoped_search.status_code == 200, scoped_search.text
    hits = scoped_search.json()["final_hits"]
    assert any("99.99%" in h["content"] for h in hits)
    assert all(h["document_id"] in doc_ids[:2] for h in hits)

    # 6. Multi-turn conversational follow-up with coreference resolution
    t1 = client.post(
        "/api/v1/chat/query",
        headers=hdr,
        json={"query": "What is the uptime SLA for Tier-1 PaymentAPI?"},
    )
    assert t1.status_code == 200, t1.text
    conv_id = t1.json()["conversation_id"]

    t2 = client.post(
        "/api/v1/chat/query",
        headers=hdr,
        json={"query": "Who maintains it?", "conversation_id": conv_id},
    )
    assert t2.status_code == 200, t2.text
    assert t2.json()["retrieval_trace"]["understanding"]["coreference_resolved"] is True

    # 7. Trigger live evaluation dataset & run via REST API
    ds = client.post(
        "/api/v1/evaluations/datasets",
        headers=hdr,
        json={
            "name": "E2E Mini Golden",
            "description": "Smoke evaluation dataset",
            "cases": [
                {
                    "case_key": "E1",
                    "question": "What is the monthly cost of VectorCluster?",
                    "expected_answer": "VectorCluster costs 4200 USD monthly in us-east-1.",
                    "relevant_doc_keys": ["costs.csv"],
                    "difficulty": "easy",
                },
                {
                    "case_key": "E2",
                    "question": "What TLS version does Gateway Config require?",
                    "expected_answer": "TLS version 1.3 with token_ttl_min 30.",
                    "relevant_doc_keys": ["config.json"],
                    "difficulty": "easy",
                },
            ],
        },
    )
    assert ds.status_code == 201, ds.text
    ds_id = ds.json()["id"]

    ev_run = client.post(
        "/api/v1/evaluations/runs",
        headers=hdr,
        json={
            "dataset_id": ds_id,
            "name": "E2E_Hybrid_Run",
            "retrieval_mode": "hybrid",
            "fusion_method": "rrf",
            "vector_backend": "qdrant",
            "rerank": True,
        },
    )
    assert ev_run.status_code == 201, ev_run.text
    assert ev_run.json()["status"] == "completed"
    assert ev_run.json()["case_count"] == 2
    assert ev_run.json()["retrieval_metrics"]["hit_rate_at_5"] >= 0.5

    # 8. Controlled re-embedding migration
    mig = client.post("/api/v1/models/migrate-embeddings", headers=hdr)
    assert mig.status_code == 200, mig.text
    assert mig.json()["status"] == "completed"
    assert mig.json()["migrated_chunks"] >= 4
