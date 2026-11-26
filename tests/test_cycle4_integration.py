from __future__ import annotations

import io
import time
import uuid
from collections.abc import Generator
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from src.core.auth import create_access_token
from src.core.constants import FeedbackDecision, UserRole
from src.ml.supervised import SupervisedFeedbackDetector
from src.models.anomaly import Anomaly
from src.models.feedback import AnomalyFeedback
from src.models.transaction import Transaction


@pytest.fixture(autouse=True)
def clean_supervised_detector() -> Generator[None, None, None]:
    """Resets SupervisedFeedbackDetector singleton between test executions."""
    SupervisedFeedbackDetector.reset_instance()
    yield
    SupervisedFeedbackDetector.reset_instance()


def test_cycle4_complete_enterprise_lifecycle(client: TestClient, db_session: Session) -> None:
    """End-to-End Enterprise Journey across all Cycle 4 capabilities:

    1. Multi-Tenant Identity & RBAC Token Issuance (Phases 1 & 2)
       - Role matrix authorization guards (ADMIN, COMPLIANCE_OFFICER, AUDITOR, INGESTION_SERVICE)
       - Strict tenant mismatch rejection
    2. Multi-Tenant Ingestion & Boundary Isolation (Phase 1)
       - Independent ingestion for Tenant Alpha and Tenant Beta
       - Cross-tenant data isolation verification (404 on cross-tenant anomaly lookups)
    3. Analyst Feedback Lifecycle & Dynamic ML Active Learning (Phase 3)
       - Compliance Officer feedback submission
       - Role-guarded ML model retraining execution
    4. Compliance Audit Export Engine - Streaming CSV/JSON (Phase 4)
       - Memory-efficient streaming CSV anomaly & transaction export
       - Multi-format precision analytics report generation
       - Strict tenant scoping in exported data
    5. Distributed Task Queue & Async Worker Architecture (Phase 5)
       - Asynchronous bulk CSV ingestion with job polling
       - Asynchronous historical re-evaluation execution
       - Cross-tenant background job isolation verification
    """
    tenant_alpha = f"corp-alpha-{uuid.uuid4().hex[:6]}"
    tenant_beta = f"corp-beta-{uuid.uuid4().hex[:6]}"
    now = datetime.now(UTC)

    # ──────────────────────────────────────────────────────────────────────────
    # Step 1: Multi-Tenant Identity & RBAC Token Issuance (Phases 1 & 2)
    # ──────────────────────────────────────────────────────────────────────────
    alpha_admin_token = create_access_token("alpha_admin", UserRole.ADMIN, tenant_alpha)
    alpha_comp_token = create_access_token(
        "alpha_compliance", UserRole.COMPLIANCE_OFFICER, tenant_alpha
    )
    alpha_audit_token = create_access_token("alpha_auditor", UserRole.AUDITOR, tenant_alpha)
    alpha_ingest_token = create_access_token(
        "alpha_ingest", UserRole.INGESTION_SERVICE, tenant_alpha
    )

    beta_admin_token = create_access_token("beta_admin", UserRole.ADMIN, tenant_beta)

    alpha_admin_headers = {
        "Authorization": f"Bearer {alpha_admin_token}",
        "X-Tenant-ID": tenant_alpha,
    }
    alpha_comp_headers = {
        "Authorization": f"Bearer {alpha_comp_token}",
        "X-Tenant-ID": tenant_alpha,
    }
    alpha_audit_headers = {
        "Authorization": f"Bearer {alpha_audit_token}",
        "X-Tenant-ID": tenant_alpha,
    }
    alpha_ingest_headers = {
        "Authorization": f"Bearer {alpha_ingest_token}",
        "X-Tenant-ID": tenant_alpha,
    }
    beta_admin_headers = {
        "Authorization": f"Bearer {beta_admin_token}",
        "X-Tenant-ID": tenant_beta,
    }

    # 1a. Verify tenant mismatch rejection (JWT claim != X-Tenant-ID)
    resp_mismatch = client.get(
        "/api/v1/anomalies",
        headers={"Authorization": f"Bearer {alpha_admin_token}", "X-Tenant-ID": tenant_beta},
    )
    assert resp_mismatch.status_code == 403
    assert "Tenant mismatch" in resp_mismatch.json()["detail"]

    # 1b. Verify RBAC matrix: AUDITOR cannot create rules
    rule_payload = {
        "name": f"Alpha-Ceiling-{uuid.uuid4().hex[:4]}",
        "rule_type": "THRESHOLD",
        "severity": "HIGH",
        "parameters": {"max_amount": 5000.00},
        "is_active": True,
    }
    resp_audit_create = client.post(
        "/api/v1/rules",
        json=rule_payload,
        headers=alpha_audit_headers,
    )
    assert resp_audit_create.status_code == 403

    # 1c. ADMIN successfully registers tenant-scoped rule
    resp_admin_create = client.post(
        "/api/v1/rules",
        json=rule_payload,
        headers=alpha_admin_headers,
    )
    assert resp_admin_create.status_code == 201
    alpha_rule_id = resp_admin_create.json()["id"]

    # ──────────────────────────────────────────────────────────────────────────
    # Step 2: Multi-Tenant Ingestion & Boundary Isolation (Phase 1)
    # ──────────────────────────────────────────────────────────────────────────
    # 2a. Tenant Alpha Ingestion Service ingests transaction exceeding rule ceiling
    alpha_tx_ref = f"TX-ALPHA-{uuid.uuid4().hex[:6]}"
    alpha_tx_payload = {
        "transaction_ref": alpha_tx_ref,
        "account_id": "ACC-ALPHA-01",
        "amount": 12500.00,
        "currency": "USD",
        "category": "EQUIPMENT",
        "occurred_at": (now - timedelta(hours=2)).isoformat(),
    }
    resp_alpha_tx = client.post(
        "/api/v1/transactions",
        json=alpha_tx_payload,
        headers=alpha_ingest_headers,
    )
    assert resp_alpha_tx.status_code == 201
    alpha_tx_data = resp_alpha_tx.json()
    assert alpha_tx_data["anomalies_detected"] >= 1
    alpha_anomaly_id = alpha_tx_data["anomalies"][0]["id"]

    # 2b. Tenant Beta Admin ingests transaction under Beta tenant
    beta_tx_ref = f"TX-BETA-{uuid.uuid4().hex[:6]}"
    beta_tx_payload = {
        "transaction_ref": beta_tx_ref,
        "account_id": "ACC-BETA-01",
        "amount": 9900.00,
        "currency": "USD",
        "category": "SERVICES",
        "occurred_at": (now - timedelta(hours=1)).isoformat(),
    }
    resp_beta_tx = client.post(
        "/api/v1/transactions",
        json=beta_tx_payload,
        headers=beta_admin_headers,
    )
    assert resp_beta_tx.status_code == 201

    # 2c. Verify cross-tenant isolation: Tenant Beta cannot access Tenant Alpha anomaly
    resp_cross_read = client.get(
        f"/api/v1/anomalies/{alpha_anomaly_id}",
        headers=beta_admin_headers,
    )
    assert resp_cross_read.status_code == 404

    # ──────────────────────────────────────────────────────────────────────────
    # Step 3: Analyst Feedback Lifecycle & Dynamic ML Active Learning (Phase 3)
    # ──────────────────────────────────────────────────────────────────────────
    # 3a. Seed feedback samples for active learning in Tenant Alpha
    decisions = [
        FeedbackDecision.CONFIRMED,
        FeedbackDecision.DISMISSED,
        FeedbackDecision.CONFIRMED,
        FeedbackDecision.DISMISSED,
    ]
    for idx, dec in enumerate(decisions):
        t_id = uuid.uuid4()
        a_id = uuid.uuid4()
        sample_tx = Transaction(
            id=t_id,
            transaction_ref=f"TX-ALPHA-FB-{idx}-{uuid.uuid4().hex[:4]}",
            account_id=f"ACC-ALPHA-{idx}",
            amount=Decimal("4500.00"),
            currency="USD",
            category="OPERATIONS",
            occurred_at=now - timedelta(days=idx + 1),
            tenant_id=tenant_alpha,
        )
        db_session.add(sample_tx)
        sample_anom = Anomaly(
            id=a_id,
            transaction_id=t_id,
            account_id=sample_tx.account_id,
            severity="MEDIUM",
            detection_method="RULE",
            status=dec.value,
            tenant_id=tenant_alpha,
        )
        db_session.add(sample_anom)
        sample_fb = AnomalyFeedback(
            anomaly_id=a_id,
            decision=dec.value,
            reviewer="alpha_compliance",
        )
        db_session.add(sample_fb)
    db_session.commit()

    # 3b. Compliance Officer submits triage feedback on the live anomaly
    feedback_payload = {
        "decision": "DISMISSED",
        "reviewer": "alpha_compliance",
        "notes": "Verified pre-approved capital expenditure exception.",
    }
    resp_fb = client.patch(
        f"/api/v1/anomalies/{alpha_anomaly_id}/triage",
        json=feedback_payload,
        headers=alpha_comp_headers,
    )
    assert resp_fb.status_code == 200
    assert resp_fb.json()["status"] == "DISMISSED"

    # 3c. Verify RBAC guard on ML retraining: INGESTION_SERVICE cannot trigger training
    resp_ingest_train = client.post(
        "/api/v1/ml/train-feedback",
        json={"min_samples": 4, "dry_run": True},
        headers=alpha_ingest_headers,
    )
    assert resp_ingest_train.status_code == 403

    # 3d. ADMIN triggers dynamic ML model retraining
    resp_train = client.post(
        "/api/v1/ml/train-feedback",
        json={"min_samples": 4, "dry_run": True},
        headers=alpha_admin_headers,
    )
    assert resp_train.status_code == 200
    train_data = resp_train.json()
    assert train_data["samples_count"] >= 4
    assert train_data["confirmed_count"] >= 1
    assert train_data["dismissed_count"] >= 1
    assert "accuracy" in train_data["metrics"]

    # ──────────────────────────────────────────────────────────────────────────
    # Step 4: Compliance Audit Export Engine - Streaming CSV/JSON (Phase 4)
    # ──────────────────────────────────────────────────────────────────────────
    # 4a. Auditor exports anomalies as streaming CSV
    resp_csv_anom = client.get(
        "/api/v1/anomalies/export",
        headers=alpha_audit_headers,
    )
    assert resp_csv_anom.status_code == 200
    assert "text/csv" in resp_csv_anom.headers["content-type"]
    assert f"anomalies_export_{tenant_alpha}_" in resp_csv_anom.headers["content-disposition"]
    csv_anom_text = resp_csv_anom.text
    assert str(alpha_anomaly_id) in csv_anom_text
    assert beta_tx_ref not in csv_anom_text

    # 4b. Auditor exports transactions as streaming CSV
    resp_csv_tx = client.get(
        "/api/v1/transactions/export",
        headers=alpha_audit_headers,
    )
    assert resp_csv_tx.status_code == 200
    assert "text/csv" in resp_csv_tx.headers["content-type"]
    assert f"transactions_export_{tenant_alpha}_" in resp_csv_tx.headers["content-disposition"]
    csv_tx_text = resp_csv_tx.text
    assert alpha_tx_ref in csv_tx_text
    assert beta_tx_ref not in csv_tx_text

    # 4c. Precision report generation in JSON and CSV formats
    resp_rep_json = client.get(
        "/api/v1/reports/precision?format=json",
        headers=alpha_audit_headers,
    )
    assert resp_rep_json.status_code == 200
    rep_json = resp_rep_json.json()
    assert rep_json["tenant_id"] == tenant_alpha
    assert "summary" in rep_json
    assert "total_anomalies" in rep_json["summary"]

    resp_rep_csv = client.get(
        "/api/v1/reports/precision?format=csv",
        headers=alpha_audit_headers,
    )
    assert resp_rep_csv.status_code == 200
    assert "text/csv" in resp_rep_csv.headers["content-type"]
    assert "rule_id,rule_name,rule_type" in resp_rep_csv.text

    # ──────────────────────────────────────────────────────────────────────────
    # Step 5: Distributed Task Queue & Async Worker Architecture (Phase 5)
    # ──────────────────────────────────────────────────────────────────────────
    # 5a. Asynchronous Bulk CSV Upload
    csv_content = (
        "transaction_ref,account_id,amount,currency,category,merchant_name,metadata,occurred_at\n"
        f"TX-ASYNC-C4-1,ACC-ASYNC,150.00,USD,GENERAL,MerchantA,{{}},{now.isoformat()}\n"
        f"TX-ASYNC-C4-2,ACC-ASYNC,8200.00,USD,GENERAL,MerchantB,{{}},{now.isoformat()}\n"
    )
    files = {
        "file": ("bulk_cycle4.csv", io.BytesIO(csv_content.encode("utf-8")), "text/csv"),
    }
    resp_async_csv = client.post(
        "/api/v1/transactions/upload/async",
        files=files,
        headers=alpha_ingest_headers,
    )
    assert resp_async_csv.status_code == 202
    csv_job_id = resp_async_csv.json()["id"]

    # Poll CSV upload job until COMPLETED
    max_wait = 5.0
    start = time.time()
    csv_completed = False
    while time.time() - start < max_wait:
        resp_job = client.get(f"/api/v1/jobs/{csv_job_id}", headers=alpha_audit_headers)
        assert resp_job.status_code == 200
        job_data = resp_job.json()
        if job_data["status"] == "COMPLETED":
            csv_completed = True
            assert job_data["progress_pct"] == 100
            assert job_data["result_summary"]["successful_inserts"] == 2
            assert job_data["result_summary"]["anomalies_detected"] >= 1
            break
        elif job_data["status"] == "FAILED":
            pytest.fail(f"CSV job failed: {job_data.get('error_message')}")
        time.sleep(0.05)

    assert csv_completed, f"CSV Job {csv_job_id} did not complete within {max_wait}s"

    # 5b. Cross-tenant background job boundary: Tenant Beta cannot inspect Alpha job
    resp_cross_job = client.get(f"/api/v1/jobs/{csv_job_id}", headers=beta_admin_headers)
    assert resp_cross_job.status_code == 404

    # 5c. Asynchronous Historical Re-Evaluation
    reeval_payload = {
        "lookback_days": 14,
        "rule_ids": [str(alpha_rule_id)],
    }
    resp_async_reeval = client.post(
        "/api/v1/detection/re-evaluate/async",
        json=reeval_payload,
        headers=alpha_admin_headers,
    )
    assert resp_async_reeval.status_code == 202
    reeval_job_id = resp_async_reeval.json()["id"]

    # Poll Re-evaluation job until COMPLETED
    start = time.time()
    reeval_completed = False
    while time.time() - start < max_wait:
        resp_reeval_job = client.get(f"/api/v1/jobs/{reeval_job_id}", headers=alpha_audit_headers)
        assert resp_reeval_job.status_code == 200
        r_data = resp_reeval_job.json()
        if r_data["status"] == "COMPLETED":
            reeval_completed = True
            assert r_data["progress_pct"] == 100
            assert r_data["result_summary"]["transactions_scanned"] >= 1
            break
        elif r_data["status"] == "FAILED":
            pytest.fail(f"Re-evaluation job failed: {r_data.get('error_message')}")
        time.sleep(0.05)

    assert reeval_completed, f"Reeval Job {reeval_job_id} did not complete within {max_wait}s"
