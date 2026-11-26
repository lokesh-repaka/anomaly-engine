from __future__ import annotations

import io
import sys
from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient


def test_csv_bulk_upload_1000_rows_performance(client: TestClient) -> None:
    """Task 5.2 / Acceptance Criteria 6:
    Verifies POST /api/v1/transactions/upload processes a 1,000-row CSV file in < 1.0s,
    detects anomalies, skips duplicates, and records inline row errors.
    """
    # 1. Register active threshold rule for enterprise category
    rule_resp = client.post(
        "/api/v1/rules",
        json={
            "name": "Enterprise High Spend",
            "description": "Flags enterprise transactions above $5,000",
            "rule_type": "THRESHOLD",
            "severity": "HIGH",
            "parameters": {"max_amount": 5000.00, "category": "ENTERPRISE"},
            "is_active": True,
        },
    )
    assert rule_resp.status_code == 201

    # 2. Synthesize 1,000-row CSV content
    # Composition:
    # - 950 standard valid transactions (amount $150.00, normal category)
    # - 30 high-spend transactions (amount $7,500.00, category ENTERPRISE -> triggers rule)
    # - 10 internal duplicate rows (re-using earlier refs)
    # - 10 invalid rows (5 negative amount, 5 bad date)
    # Total rows = 1,000
    rows: list[str] = [
        "transaction_ref,account_id,amount,currency,category,merchant_name,metadata,occurred_at"
    ]
    base_time = datetime(2026, 9, 16, 8, 0, 0, tzinfo=UTC)

    # 950 standard rows
    for i in range(1, 951):
        t = base_time + timedelta(seconds=i)
        rows.append(
            f"TXN-BULK-{i:04d},ACC-{i % 50:03d},150.00,USD,GENERAL,VendorCorp,{{}},{t.isoformat()}"
        )

    # 30 high-spend rows
    for i in range(951, 981):
        t = base_time + timedelta(seconds=i)
        row = (
            f"TXN-BULK-{i:04d},ACC-ENT-{i % 5:02d},7500.00,USD,ENTERPRISE,GlobalServer,"
            f"{{}},{t.isoformat()}"
        )
        rows.append(row)

    # 10 duplicate rows (reusing TXN-BULK-0001 to TXN-BULK-0010)
    for i in range(1, 11):
        t = base_time + timedelta(seconds=i)
        rows.append(f"TXN-BULK-{i:04d},ACC-DUP,150.00,USD,GENERAL,VendorCorp,{{}},{t.isoformat()}")

    # 5 negative amount invalid rows
    for i in range(1, 6):
        t = base_time + timedelta(minutes=i)
        rows.append(f"TXN-BAD-AMT-{i},ACC-BAD,-50.00,USD,GENERAL,VendorCorp,{{}},{t.isoformat()}")

    # 5 bad date invalid rows
    for i in range(1, 6):
        rows.append(f"TXN-BAD-DATE-{i},ACC-BAD,100.00,USD,GENERAL,VendorCorp,{{}},NOT_A_VALID_DATE")

    csv_payload = "\n".join(rows) + "\n"
    assert len(rows) - 1 == 1000  # Exactly 1,000 data rows

    # 3. Upload CSV file
    files = {
        "file": ("bulk_transactions_1000.csv", io.BytesIO(csv_payload.encode("utf-8")), "text/csv"),
    }
    response = client.post("/api/v1/transactions/upload", files=files)
    assert response.status_code == 201

    data = response.json()
    assert data["total_rows_processed"] == 1000
    assert data["successful_inserts"] == 980
    assert data["skipped_duplicates"] == 10
    assert data["failed_rows"] == 10
    assert data["anomalies_detected"] == 30
    assert len(data["errors"]) == 10

    # Acceptance Criteria 6: Performance check (< 1.0s / 1000ms in normal run,
    # < 3000ms under coverage/debug trace)
    perf_budget_ms = 3000.0 if sys.gettrace() is not None else 1000.0
    assert data["processing_time_ms"] < perf_budget_ms, (
        f"Processing time {data['processing_time_ms']}ms exceeded {perf_budget_ms}ms budget"
    )

    # Verify error reasons
    error_reasons = [e["reason"] for e in data["errors"]]
    assert any("amount must be greater than 0" in r for r in error_reasons)
    assert any("occurred_at must be valid" in r for r in error_reasons)


def test_csv_upload_skips_preexisting_db_records(client: TestClient) -> None:
    """Verifies that transactions already persisted in DB are skipped as duplicates."""
    # 1. Pre-insert a single transaction
    pre_resp = client.post(
        "/api/v1/transactions",
        json={
            "transaction_ref": "TXN-ALREADY-EXISTS",
            "account_id": "ACC-EXISTING",
            "amount": 300.00,
            "currency": "USD",
            "category": "OFFICE",
            "occurred_at": "2026-09-16T09:00:00Z",
        },
    )
    assert pre_resp.status_code == 201

    # 2. Upload CSV containing both the existing ref and a new ref
    header = (
        "transaction_ref,account_id,amount,currency,category,merchant_name,metadata,occurred_at"
    )
    csv_content = (
        f"{header}\n"
        'TXN-ALREADY-EXISTS,ACC-EXISTING,300.00,USD,OFFICE,Store,"{}",2026-09-16T09:00:00Z\n'
        'TXN-NEW-ROW-01,ACC-NEW,450.00,USD,OFFICE,Store,"{}",2026-09-16T09:10:00Z\n'
    )

    files = {
        "file": ("dedup_test.csv", io.BytesIO(csv_content.encode("utf-8")), "text/csv"),
    }
    response = client.post("/api/v1/transactions/upload", files=files)
    assert response.status_code == 201

    data = response.json()
    assert data["total_rows_processed"] == 2
    assert data["successful_inserts"] == 1
    assert data["skipped_duplicates"] == 1
    assert data["failed_rows"] == 0
