from __future__ import annotations

import io
import uuid
from datetime import UTC, datetime
from decimal import Decimal

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from src.core.constants import RuleType, Severity
from src.models.rule import Rule
from src.models.transaction import Transaction


def test_create_single_transaction_clean(client: TestClient) -> None:
    """Verifies ingesting a normal transaction with no rule violations."""
    payload = {
        "transaction_ref": "TXN-CLEAN-01",
        "account_id": "ACC-9901",
        "amount": 150.00,
        "currency": "USD",
        "category": "OFFICE",
        "merchant_name": "Office Supplies Co",
        "metadata": {"source": "web_portal"},
        "occurred_at": "2026-09-16T10:00:00Z",
    }

    response = client.post("/api/v1/transactions", json=payload)
    assert response.status_code == 201
    data = response.json()
    assert data["transaction_ref"] == payload["transaction_ref"]
    assert data["account_id"] == payload["account_id"]
    assert float(data["amount"]) == 150.00
    assert data["currency"] == "USD"
    assert data["category"] == "OFFICE"
    assert data["anomalies_detected"] == 0
    assert data["anomalies"] == []
    assert "id" in data
    assert "created_at" in data


def test_create_transaction_triggers_detection_rule(
    client: TestClient, db_session: Session
) -> None:
    """Verifies ingesting a transaction that triggers an active threshold rule."""
    rule = Rule(
        name="High Spend Rule",
        rule_type=RuleType.THRESHOLD.value,
        severity=Severity.HIGH.value,
        parameters={"max_amount": 1000.00, "category": "SOFTWARE"},
        is_active=True,
    )
    db_session.add(rule)
    db_session.commit()
    db_session.refresh(rule)

    payload = {
        "transaction_ref": "TXN-TRIGGER-01",
        "account_id": "ACC-9902",
        "amount": 2500.00,
        "currency": "USD",
        "category": "SOFTWARE",
        "occurred_at": "2026-09-16T12:00:00Z",
    }

    response = client.post("/api/v1/transactions", json=payload)
    assert response.status_code == 201
    data = response.json()
    assert data["anomalies_detected"] == 1
    assert len(data["anomalies"]) == 1
    anom = data["anomalies"][0]
    assert anom["severity"] == "HIGH"
    assert anom["rule_name"] == "High Spend Rule"
    assert anom["details"]["threshold"] == 1000.00
    assert anom["details"]["actual_amount"] == 2500.00


def test_create_transaction_duplicate_ref_conflict(client: TestClient) -> None:
    """Verifies duplicate transaction_ref returns 409 Conflict with RFC 7807 problem details."""
    payload = {
        "transaction_ref": "TXN-DUP-01",
        "account_id": "ACC-9903",
        "amount": 50.00,
        "category": "FOOD",
        "occurred_at": "2026-09-16T14:00:00Z",
    }

    resp1 = client.post("/api/v1/transactions", json=payload)
    assert resp1.status_code == 201

    resp2 = client.post("/api/v1/transactions", json=payload)
    assert resp2.status_code == 409
    assert resp2.headers.get("content-type") == "application/problem+json"
    err = resp2.json()
    assert err["code"] == "DUPLICATE_TRANSACTION_REF"
    assert "already exists" in err["detail"]


def test_create_transaction_validation_errors(client: TestClient) -> None:
    """Verifies schema validation on zero/negative amounts or missing fields."""
    # Negative amount
    resp = client.post(
        "/api/v1/transactions",
        json={
            "transaction_ref": "TXN-INVALID-01",
            "account_id": "ACC-1",
            "amount": -10.00,
            "category": "MISC",
            "occurred_at": "2026-09-16T10:00:00Z",
        },
    )
    assert resp.status_code == 422
    assert resp.headers.get("content-type") == "application/problem+json"


def test_batch_ingestion_success(client: TestClient) -> None:
    """Verifies POST /api/v1/transactions/batch creates multiple transactions atomically."""
    payload = {
        "transactions": [
            {
                "transaction_ref": "TXN-BATCH-01",
                "account_id": "ACC-BATCH",
                "amount": 100.00,
                "category": "TOOLS",
                "occurred_at": "2026-09-16T10:00:00Z",
            },
            {
                "transaction_ref": "TXN-BATCH-02",
                "account_id": "ACC-BATCH",
                "amount": 200.00,
                "category": "TOOLS",
                "occurred_at": "2026-09-16T10:01:00Z",
            },
        ]
    }

    response = client.post("/api/v1/transactions/batch", json=payload)
    assert response.status_code == 201
    data = response.json()
    assert data["total"] == 2
    assert data["inserted"] == 2
    assert len(data["items"]) == 2


def test_batch_ingestion_duplicate_within_batch(client: TestClient) -> None:
    """Verifies that internal duplicates in batch payload trigger 409 Conflict."""
    payload = {
        "transactions": [
            {
                "transaction_ref": "TXN-BATCH-DUP",
                "account_id": "ACC-BATCH",
                "amount": 100.00,
                "category": "TOOLS",
                "occurred_at": "2026-09-16T10:00:00Z",
            },
            {
                "transaction_ref": "TXN-BATCH-DUP",
                "account_id": "ACC-BATCH",
                "amount": 200.00,
                "category": "TOOLS",
                "occurred_at": "2026-09-16T10:01:00Z",
            },
        ]
    }

    response = client.post("/api/v1/transactions/batch", json=payload)
    assert response.status_code == 409
    assert response.json()["code"] == "BATCH_DUPLICATE_REF"


def test_csv_upload_success_and_error_handling(client: TestClient) -> None:
    """Verifies POST /api/v1/transactions/upload handles valid rows, duplicates, and row errors."""
    header = (
        "transaction_ref,account_id,amount,currency,category,merchant_name,metadata,occurred_at"
    )
    csv_content = (
        f"{header}\n"
        'TXN-CSV-01,ACC-CSV,500.00,USD,SOFTWARE,CloudHost,"{}",2026-09-16T10:00:00Z\n'
        'TXN-CSV-02,ACC-CSV,1200.00,USD,HARDWARE,ServerCo,"{}",2026-09-16T10:05:00Z\n'
        'TXN-CSV-01,ACC-CSV,500.00,USD,SOFTWARE,CloudHost,"{}",2026-09-16T10:00:00Z\n'
        'TXN-CSV-BAD,ACC-CSV,-50.00,USD,SUPPLIES,BadCo,"{}",2026-09-16T10:10:00Z\n'
    )
    files = {
        "file": ("transactions.csv", io.BytesIO(csv_content.encode("utf-8")), "text/csv"),
    }
    response = client.post("/api/v1/transactions/upload", files=files)
    assert response.status_code == 201
    data = response.json()
    assert data["total_rows_processed"] == 4
    assert data["successful_inserts"] == 2
    assert data["skipped_duplicates"] == 1
    assert data["failed_rows"] == 1
    assert len(data["errors"]) == 1
    assert data["errors"][0]["row"] == 4
    assert "amount must be greater than 0" in data["errors"][0]["reason"]


def test_csv_upload_invalid_file_extension(client: TestClient) -> None:
    """Verifies uploading non-csv file returns 400 Bad Request."""
    files = {"file": ("data.json", io.BytesIO(b'{"key": "val"}'), "application/json")}
    response = client.post("/api/v1/transactions/upload", files=files)
    assert response.status_code == 400
    assert "must be a CSV file" in response.json()["detail"]


def test_csv_upload_missing_required_columns(client: TestClient) -> None:
    """Verifies CSV without mandatory headers returns 400 Bad Request."""
    bad_csv = "col1,col2,col3\nval1,val2,val3\n"
    files = {"file": ("bad.csv", io.BytesIO(bad_csv.encode("utf-8")), "text/csv")}
    response = client.post("/api/v1/transactions/upload", files=files)
    assert response.status_code == 400
    assert "missing required columns" in response.json()["detail"].lower()


def test_list_transactions_filters_and_pagination(client: TestClient, db_session: Session) -> None:
    """Verifies GET /api/v1/transactions querying, sorting, and pagination."""
    t1 = Transaction(
        transaction_ref="TXN-QUERY-01",
        account_id="ACC-Q1",
        amount=Decimal("100.00"),
        currency="USD",
        category="CAT-A",
        occurred_at=datetime(2026, 9, 16, 10, 0, 0, tzinfo=UTC),
    )
    t2 = Transaction(
        transaction_ref="TXN-QUERY-02",
        account_id="ACC-Q1",
        amount=Decimal("500.00"),
        currency="USD",
        category="CAT-B",
        occurred_at=datetime(2026, 9, 16, 11, 0, 0, tzinfo=UTC),
    )
    t3 = Transaction(
        transaction_ref="TXN-QUERY-03",
        account_id="ACC-Q2",
        amount=Decimal("250.00"),
        currency="EUR",
        category="CAT-A",
        occurred_at=datetime(2026, 9, 16, 12, 0, 0, tzinfo=UTC),
    )
    db_session.add_all([t1, t2, t3])
    db_session.commit()

    # Filter by account_id=ACC-Q1
    resp_acc = client.get("/api/v1/transactions?account_id=ACC-Q1")
    assert resp_acc.status_code == 200
    data_acc = resp_acc.json()
    assert data_acc["pagination"]["total"] == 2

    # Filter by currency=EUR
    resp_curr = client.get("/api/v1/transactions?currency=EUR")
    assert resp_curr.status_code == 200
    assert resp_curr.json()["pagination"]["total"] == 1

    # Filter by min_amount and max_amount
    resp_range = client.get("/api/v1/transactions?min_amount=200&max_amount=600")
    assert resp_range.status_code == 200
    assert resp_range.json()["pagination"]["total"] == 2

    # Sort by amount asc
    resp_sort = client.get("/api/v1/transactions?sort_by=amount&sort_order=asc")
    assert resp_sort.status_code == 200
    amounts = [float(x["amount"]) for x in resp_sort.json()["items"]]
    assert amounts == sorted(amounts)

    # Pagination
    resp_page = client.get("/api/v1/transactions?page=1&page_size=2")
    assert resp_page.status_code == 200
    assert len(resp_page.json()["items"]) == 2
    assert resp_page.json()["pagination"]["has_next"] is True


def test_get_transaction_by_id(client: TestClient, db_session: Session) -> None:
    """Verifies GET /api/v1/transactions/{id} returns transaction and anomalies, or 404."""
    txn = Transaction(
        transaction_ref="TXN-GET-01",
        account_id="ACC-GET",
        amount=Decimal("350.00"),
        currency="USD",
        category="MISC",
        occurred_at=datetime.now(UTC),
    )
    db_session.add(txn)
    db_session.commit()
    db_session.refresh(txn)

    response = client.get(f"/api/v1/transactions/{txn.id}")
    assert response.status_code == 200
    data = response.json()
    assert data["id"] == str(txn.id)
    assert data["transaction_ref"] == "TXN-GET-01"

    # Nonexistent UUID -> 404
    fake_id = str(uuid.uuid4())
    resp_404 = client.get(f"/api/v1/transactions/{fake_id}")
    assert resp_404.status_code == 404
    assert resp_404.headers.get("content-type") == "application/problem+json"


def test_create_transaction_idempotency(client: TestClient) -> None:
    """Verifies that requests with identical Idempotency-Key return cached response without error."""
    payload = {
        "transaction_ref": "TXN-IDEMP-01",
        "account_id": "ACC-IDEMP",
        "amount": 250.00,
        "category": "TRAVEL",
        "occurred_at": "2026-09-16T12:00:00Z",
    }
    headers = {"Idempotency-Key": "idemp-test-uuid-12345"}

    # First attempt: succeeds and creates transaction
    resp1 = client.post("/api/v1/transactions", json=payload, headers=headers)
    assert resp1.status_code == 201
    data1 = resp1.json()
    assert data1["transaction_ref"] == "TXN-IDEMP-01"

    # Second attempt with same Idempotency-Key: succeeds with identical response without 409 Conflict
    resp2 = client.post("/api/v1/transactions", json=payload, headers=headers)
    assert resp2.status_code in (200, 201)
    data2 = resp2.json()
    assert data2["id"] == data1["id"]
    assert data2["transaction_ref"] == "TXN-IDEMP-01"

