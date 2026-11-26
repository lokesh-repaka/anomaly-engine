from __future__ import annotations

import uuid
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient

from src.config import get_settings
from src.core.auth import create_access_token
from src.core.constants import UserRole


def test_auth_token_issuance_and_introspection(client: TestClient) -> None:
    """Verifies token generation endpoint and GET /api/v1/auth/me token introspection."""
    tenant = f"tenant-{uuid.uuid4().hex[:6]}"
    # Generate token
    token_resp = client.post(
        "/api/v1/auth/token",
        json={
            "username": "compliance_officer_jane",
            "role": "COMPLIANCE_OFFICER",
            "tenant_id": tenant,
        },
    )
    assert token_resp.status_code == 200
    data = token_resp.json()
    assert "access_token" in data
    assert data["role"] == "COMPLIANCE_OFFICER"
    assert data["tenant_id"] == tenant
    assert data["expires_in"] == 3600

    token = data["access_token"]

    # Introspect token via /auth/me
    me_resp = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert me_resp.status_code == 200
    me_data = me_resp.json()
    assert me_data["username"] == "compliance_officer_jane"
    assert me_data["role"] == "COMPLIANCE_OFFICER"
    assert me_data["tenant_id"] == tenant


def test_token_tampering_and_expiration(client: TestClient) -> None:
    """Verifies that forged or expired tokens are rejected with 401."""
    # 1. Tampered token
    resp = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": "Bearer forged.invalid.token"},
    )
    assert resp.status_code == 401

    # 2. Expired token
    expired_token = create_access_token(
        username="expired_user",
        role=UserRole.ADMIN,
        expires_delta=timedelta(seconds=-10),
    )
    resp_expired = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {expired_token}"},
    )
    assert resp_expired.status_code == 401


def test_cross_tenant_token_spoofing_prevention(client: TestClient) -> None:
    """Verifies that specifying a mismatched X-Tenant-ID header against JWT token returns 403."""
    token = create_access_token(
        username="user_a",
        role=UserRole.ADMIN,
        tenant_id="tenant-alpha",
    )
    # Attempt to spoof tenant-beta using tenant-alpha token
    resp = client.get(
        "/api/v1/transactions",
        headers={
            "Authorization": f"Bearer {token}",
            "X-Tenant-ID": "tenant-beta",
        },
    )
    assert resp.status_code == 403
    assert "Tenant mismatch" in resp.json()["detail"]


def test_rbac_matrix_permissions(client: TestClient) -> None:
    """Verifies endpoint-level role authorization rules across all 4 system roles."""
    tenant = f"rbac-tenant-{uuid.uuid4().hex[:6]}"

    admin_token = create_access_token("admin_usr", UserRole.ADMIN, tenant)
    compliance_token = create_access_token("comp_usr", UserRole.COMPLIANCE_OFFICER, tenant)
    auditor_token = create_access_token("audit_usr", UserRole.AUDITOR, tenant)
    ingest_token = create_access_token("ingest_svc", UserRole.INGESTION_SERVICE, tenant)

    rule_payload = {
        "name": f"Rule-RBAC-{uuid.uuid4().hex[:6]}",
        "rule_type": "THRESHOLD",
        "severity": "HIGH",
        "parameters": {"max_amount": 250.00},
        "is_active": True,
    }

    # 1. Rule Creation: Only ADMIN allowed
    # AUDITOR -> 403
    resp = client.post(
        "/api/v1/rules",
        json=rule_payload,
        headers={"Authorization": f"Bearer {auditor_token}"},
    )
    assert resp.status_code == 403

    # COMPLIANCE_OFFICER -> 403
    resp = client.post(
        "/api/v1/rules",
        json=rule_payload,
        headers={"Authorization": f"Bearer {compliance_token}"},
    )
    assert resp.status_code == 403

    # INGESTION_SERVICE -> 403
    resp = client.post(
        "/api/v1/rules",
        json=rule_payload,
        headers={"Authorization": f"Bearer {ingest_token}"},
    )
    assert resp.status_code == 403

    # ADMIN -> 201
    resp_admin = client.post(
        "/api/v1/rules",
        json=rule_payload,
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert resp_admin.status_code == 201

    # 2. Transaction Ingestion: Only ADMIN and INGESTION_SERVICE allowed
    tx_payload = {
        "transaction_ref": f"TX-RBAC-{uuid.uuid4().hex[:6]}",
        "account_id": "ACC-RBAC",
        "amount": "500.00",
        "currency": "USD",
        "category": "TEST",
        "occurred_at": "2026-03-01T12:00:00Z",
    }
    # AUDITOR -> 403
    resp_audit_ingest = client.post(
        "/api/v1/transactions",
        json=tx_payload,
        headers={"Authorization": f"Bearer {auditor_token}"},
    )
    assert resp_audit_ingest.status_code == 403

    # INGESTION_SERVICE -> 201
    resp_ingest_ok = client.post(
        "/api/v1/transactions",
        json=tx_payload,
        headers={"Authorization": f"Bearer {ingest_token}"},
    )
    assert resp_ingest_ok.status_code == 201
    anomalies = resp_ingest_ok.json()["anomalies"]
    assert len(anomalies) > 0
    anomaly_id = anomalies[0]["id"]

    # 3. Anomaly Triage: Only ADMIN and COMPLIANCE_OFFICER allowed
    triage_payload = {"decision": "CONFIRMED", "reviewer": "officer_1"}
    # AUDITOR -> 403
    resp_audit_triage = client.patch(
        f"/api/v1/anomalies/{anomaly_id}/triage",
        json=triage_payload,
        headers={"Authorization": f"Bearer {auditor_token}"},
    )
    assert resp_audit_triage.status_code == 403

    # INGESTION_SERVICE -> 403
    resp_ingest_triage = client.patch(
        f"/api/v1/anomalies/{anomaly_id}/triage",
        json=triage_payload,
        headers={"Authorization": f"Bearer {ingest_token}"},
    )
    assert resp_ingest_triage.status_code == 403

    # COMPLIANCE_OFFICER -> 200
    resp_comp_triage = client.patch(
        f"/api/v1/anomalies/{anomaly_id}/triage",
        json=triage_payload,
        headers={"Authorization": f"Bearer {compliance_token}"},
    )
    assert resp_comp_triage.status_code == 200

    # 4. Read-Only Queries: AUDITOR, COMPLIANCE_OFFICER, ADMIN allowed
    for t in [auditor_token, compliance_token, admin_token]:
        resp_read = client.get("/api/v1/anomalies", headers={"Authorization": f"Bearer {t}"})
        assert resp_read.status_code == 200


def test_rbac_strict_enforcement_when_enabled(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verifies that enabling RBAC_ENABLED requires credentials on all protected endpoints."""
    settings = get_settings()
    monkeypatch.setattr(settings, "RBAC_ENABLED", True)

    # Calling without authorization header should return 401
    resp = client.get("/api/v1/transactions")
    assert resp.status_code == 401
    assert "Bearer token required" in resp.json()["detail"]

    resp_rules = client.get("/api/v1/rules")
    assert resp_rules.status_code == 401
