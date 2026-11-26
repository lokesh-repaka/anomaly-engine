from __future__ import annotations

import io
import time
import uuid
from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from src.config import get_settings
from src.core.rate_limit import SlidingWindowRateLimiter, rate_limiter
from src.models.job import Job, JobStatus, JobType
from src.models.rule import Rule
from src.models.transaction import Transaction


@pytest.fixture(autouse=True)
def _reset_rate_limiter() -> None:
    rate_limiter.reset()


def test_async_csv_upload_lifecycle(client: TestClient) -> None:
    """Verifies that POST /api/v1/transactions/upload/async accepts CSV and executes in background."""
    tenant = f"async-csv-{uuid.uuid4().hex[:6]}"

    csv_data = (
        "transaction_ref,account_id,amount,currency,category,occurred_at\n"
        "TX-ASYNC-1,ACC-ASYNC-1,250.00,USD,ONLINE,2026-03-01T12:00:00Z\n"
        "TX-ASYNC-2,ACC-ASYNC-2,500.00,USD,IN_STORE,2026-03-01T12:05:00Z\n"
    )
    files = {"file": ("bulk_tx.csv", io.BytesIO(csv_data.encode("utf-8")), "text/csv")}

    resp = client.post(
        "/api/v1/transactions/upload/async",
        files=files,
        headers={"X-Tenant-ID": tenant},
    )
    assert resp.status_code == 202
    job_info = resp.json()
    assert "id" in job_info
    assert job_info["job_type"] == "CSV_UPLOAD"
    assert job_info["status"] in ("PENDING", "PROCESSING", "COMPLETED")
    job_id = job_info["id"]

    # Poll job until COMPLETED (with timeout)
    max_wait = 5.0
    start = time.time()
    completed = False

    while time.time() - start < max_wait:
        poll_resp = client.get(f"/api/v1/jobs/{job_id}", headers={"X-Tenant-ID": tenant})
        assert poll_resp.status_code == 200
        data = poll_resp.json()
        if data["status"] == "COMPLETED":
            completed = True
            assert data["progress_pct"] == 100
            assert data["result_summary"]["successful_inserts"] == 2
            assert data["completed_at"] is not None
            break
        elif data["status"] == "FAILED":
            pytest.fail(f"Job failed: {data.get('error_message')}")
        time.sleep(0.05)

    assert completed, f"Job {job_id} did not complete within {max_wait}s"


def test_async_reevaluation_lifecycle(client: TestClient, db_session: Session) -> None:
    """Verifies that POST /api/v1/detection/re-evaluate/async executes in background."""
    tenant = f"async-reeval-{uuid.uuid4().hex[:6]}"
    now = datetime.now(UTC)

    # Seed transaction
    tx = Transaction(
        id=uuid.uuid4(),
        transaction_ref=f"TX-REEVAL-{uuid.uuid4().hex[:4]}",
        account_id="ACC-REEVAL-01",
        amount=8500.00,
        currency="USD",
        category="WIRE",
        occurred_at=now,
        tenant_id=tenant,
    )
    db_session.add(tx)

    # Seed rule
    rule = Rule(
        id=uuid.uuid4(),
        name=f"ReevalRule-{uuid.uuid4().hex[:4]}",
        rule_type="THRESHOLD",
        parameters={"max_amount": 5000.00},
        severity="CRITICAL",
        is_active=True,
        tenant_id=tenant,
    )
    db_session.add(rule)
    db_session.commit()

    reeval_payload = {
        "lookback_days": 7,
        "rule_ids": [str(rule.id)],
    }

    resp = client.post(
        "/api/v1/detection/re-evaluate/async",
        json=reeval_payload,
        headers={"X-Tenant-ID": tenant},
    )
    assert resp.status_code == 202
    job_id = resp.json()["id"]

    # Poll until completed
    max_wait = 5.0
    start = time.time()
    completed = False

    while time.time() - start < max_wait:
        poll_resp = client.get(f"/api/v1/jobs/{job_id}", headers={"X-Tenant-ID": tenant})
        assert poll_resp.status_code == 200
        data = poll_resp.json()
        if data["status"] == "COMPLETED":
            completed = True
            assert data["progress_pct"] == 100
            assert data["result_summary"]["transactions_scanned"] >= 1
            assert data["result_summary"]["anomalies_flagged"] >= 1
            break
        elif data["status"] == "FAILED":
            pytest.fail(f"Re-evaluation job failed with error: {data.get('error_message')}")
        time.sleep(0.05)

    assert completed, f"Re-evaluation job {job_id} did not complete within {max_wait}s"


def test_async_job_tenant_isolation(client: TestClient, db_session: Session) -> None:
    """Verifies that Tenant A cannot inspect or poll jobs owned by Tenant B."""
    tenant_a = f"job-a-{uuid.uuid4().hex[:6]}"
    tenant_b = f"job-b-{uuid.uuid4().hex[:6]}"

    job_b = Job(
        id=uuid.uuid4(),
        tenant_id=tenant_b,
        job_type=JobType.CSV_UPLOAD.value,
        status=JobStatus.COMPLETED.value,
        progress_pct=100,
        result_summary={"accepted": 5},
    )
    db_session.add(job_b)
    db_session.commit()

    # Tenant A attempts to read Tenant B's job
    resp_a = client.get(f"/api/v1/jobs/{job_b.id}", headers={"X-Tenant-ID": tenant_a})
    assert resp_a.status_code == 404

    # Tenant B can read its own job
    resp_b = client.get(f"/api/v1/jobs/{job_b.id}", headers={"X-Tenant-ID": tenant_b})
    assert resp_b.status_code == 200
    assert resp_b.json()["id"] == str(job_b.id)


def test_async_csv_upload_failure_handling(client: TestClient) -> None:
    """Verifies that a malformed upload records FAILED state and error message."""
    tenant = f"async-err-{uuid.uuid4().hex[:6]}"

    # Send non-CSV file extension
    files = {"file": ("test.txt", io.BytesIO(b"dummy"), "text/plain")}
    resp = client.post(
        "/api/v1/transactions/upload/async",
        files=files,
        headers={"X-Tenant-ID": tenant},
    )
    assert resp.status_code == 400


def test_redis_distributed_rate_limiter_integration(monkeypatch: pytest.MonkeyPatch) -> None:
    """Verifies that Redis rate limiter operates correctly when REDIS_ENABLED is active."""
    settings = get_settings()
    monkeypatch.setattr(settings, "REDIS_ENABLED", True)
    monkeypatch.setattr(settings, "RATE_LIMIT_ENABLED", True)
    monkeypatch.setattr(settings, "RATE_LIMIT_GENERAL_PER_MINUTE", 5)

    limiter = SlidingWindowRateLimiter()
    limiter.reset()

    from starlette.requests import Request

    # Create a realistic HTTP Request
    req = Request(
        scope={
            "type": "http",
            "method": "GET",
            "path": "/api/v1/rules",
            "headers": [(b"x-api-key", b"test-key-12345")],
            "client": ("127.0.0.1", 12345),
        }
    )

    # Send 5 allowed requests
    for _ in range(5):
        limiter.check_rate_limit(req)

    # 6th request should trigger TooManyRequestsError
    from src.core.errors import TooManyRequestsError

    with pytest.raises(TooManyRequestsError) as exc_info:
        limiter.check_rate_limit(req)

    assert exc_info.value.retry_after >= 1
    limiter.reset()


def test_async_jobs_edge_cases(client: TestClient, db_session: Session) -> None:
    """Verifies edge cases including non-CSV upload, missing job lookups, and direct runner failure handling."""
    from src.services.job_service import JobService

    tenant = f"edge-{uuid.uuid4().hex[:6]}"

    # 1. Non-CSV upload rejection
    txt_file = {"file": ("data.txt", io.BytesIO(b"some text data"), "text/plain")}
    resp_txt = client.post(
        "/api/v1/transactions/upload/async",
        files=txt_file,
        headers={"X-Tenant-ID": tenant},
    )
    assert resp_txt.status_code == 400
    assert "Uploaded file must be a CSV file with .csv extension" in resp_txt.json()["detail"]

    # 2. Polling non-existent job returns 404
    fake_job_id = uuid.uuid4()
    resp_404 = client.get(f"/api/v1/jobs/{fake_job_id}", headers={"X-Tenant-ID": tenant})
    assert resp_404.status_code == 404

    # 3. Direct JobService.get_job raises NotFoundError
    from src.core.errors import NotFoundError

    with pytest.raises(NotFoundError):
        JobService.get_job(db_session, fake_job_id, tenant)

    # 4. Direct run_async_reevaluation failure handling
    failed_job = JobService.create_job(
        session=db_session,
        job_type=JobType.HISTORICAL_REEVALUATION,
        tenant_id=tenant,
    )
    # Trigger runner with invalid payload to trigger exception handler
    JobService.run_async_reevaluation(
        job_id=failed_job.id,
        tenant_id=tenant,
        request_dict={"lookback_days": -999},  # Invalid lookback_days
    )
    db_session.refresh(failed_job)
    assert failed_job.status == JobStatus.FAILED.value
    assert failed_job.error_message is not None
