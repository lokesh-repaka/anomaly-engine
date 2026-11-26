from __future__ import annotations

import math
import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from src.ml.features import FeatureExtractor
from src.models.features import TransactionFeatures
from src.models.transaction import Transaction
from src.schemas.features import TransactionFeatureVector


def test_feature_extractor_sparse_history(db_session: Session) -> None:
    """Verifies that an account with no prior history returns robust default features."""
    account = f"ACC-NEW-{uuid.uuid4().hex[:8]}"
    now = datetime(2026, 9, 17, 14, 30, 0, tzinfo=UTC)

    tx = Transaction(
        transaction_ref=f"TX-FIRST-{uuid.uuid4().hex[:6]}",
        account_id=account,
        amount=Decimal("150.00"),
        currency="USD",
        category="ELECTRONICS",
        merchant_name="Apple Store",
        occurred_at=now,
    )

    vector = FeatureExtractor.extract(tx, db_session)

    assert isinstance(vector, TransactionFeatureVector)
    assert vector.account_avg_amount_30d == 0.0
    assert vector.account_std_amount_30d == 0.0
    assert vector.account_txn_count_7d == 0
    assert vector.account_txn_count_24h == 0
    assert vector.amount_to_avg_ratio == 1.0
    assert vector.time_since_last_txn_hours == 720.0
    assert vector.is_new_vendor == 1
    assert vector.hour_of_day == 14
    assert vector.day_of_week == now.weekday()
    assert vector.amount_log == round(math.log1p(150.00), 4)

    # Array export check
    arr = vector.to_array()
    assert len(arr) == 10
    assert all(isinstance(x, float) for x in arr)


def test_feature_extractor_rich_history(db_session: Session) -> None:
    """Verifies feature calculations against account with rich 30-day transaction history."""
    account = f"ACC-RICH-{uuid.uuid4().hex[:8]}"
    base_time = datetime(2026, 9, 17, 12, 0, 0, tzinfo=UTC)

    # Seed 5 transactions across 30 days:
    # Day -20: $100
    # Day -10: $200
    # Day -3:  $300 (within 7d)
    # Day -1:  $400 (within 7d, 24h)
    # 2 hours ago: $500 (within 7d, 24h)
    seed_data = [
        (base_time - timedelta(days=20), Decimal("100.00"), "Vendor A"),
        (base_time - timedelta(days=10), Decimal("200.00"), "Vendor B"),
        (base_time - timedelta(days=3), Decimal("300.00"), "Vendor A"),
        (base_time - timedelta(hours=20), Decimal("400.00"), "Vendor C"),
        (base_time - timedelta(hours=2), Decimal("500.00"), "Vendor B"),
    ]

    for when, amt, vendor in seed_data:
        db_session.add(
            Transaction(
                transaction_ref=f"TX-HIST-{uuid.uuid4().hex[:6]}",
                account_id=account,
                amount=amt,
                currency="USD",
                category="SUPPLIES",
                merchant_name=vendor,
                occurred_at=when,
            )
        )
    db_session.commit()

    current_tx = Transaction(
        transaction_ref=f"TX-CURR-{uuid.uuid4().hex[:6]}",
        account_id=account,
        amount=Decimal("600.00"),
        currency="USD",
        category="SUPPLIES",
        merchant_name="Vendor A",
        occurred_at=base_time,
    )

    vector = FeatureExtractor.extract(current_tx, db_session)

    # Expected:
    # 30d amounts: [100, 200, 300, 400, 500] -> mean = 300.0
    # Sample variance: sum((x-300)^2)/4 = 25000 -> std = 158.11
    # 7d transactions: Day -3, Hours -20, Hours -2 -> count = 3
    # 24h transactions: Hours -20, Hours -2 -> count = 2
    # ratio: 600 / 300 = 2.0
    # time_since_last: 2.0 hours
    # is_new_vendor: Vendor A is in {Vendor A, Vendor B, Vendor C} -> 0

    assert vector.account_avg_amount_30d == 300.0
    assert vector.account_std_amount_30d == pytest.approx(158.11, abs=0.1)
    assert vector.account_txn_count_7d == 3
    assert vector.account_txn_count_24h == 2
    assert vector.amount_to_avg_ratio == 2.0
    assert vector.time_since_last_txn_hours == 2.0
    assert vector.is_new_vendor == 0


def test_feature_extractor_vendor_novelty(db_session: Session) -> None:
    """Verifies that new vendors are flagged as 1, while known vendors return 0."""
    account = f"ACC-VEND-{uuid.uuid4().hex[:8]}"
    base_time = datetime(2026, 9, 17, 10, 0, 0, tzinfo=UTC)

    # Add transaction with known vendor "Amazon"
    db_session.add(
        Transaction(
            transaction_ref=f"TX-AMZ-{uuid.uuid4().hex[:6]}",
            account_id=account,
            amount=Decimal("50.00"),
            currency="USD",
            category="RETAIL",
            merchant_name="Amazon",
            occurred_at=base_time - timedelta(days=2),
        )
    )
    db_session.commit()

    # Repeat visit to Amazon (case-insensitive) -> is_new_vendor == 0
    tx_amazon = Transaction(
        transaction_ref=f"TX-AMZ-2-{uuid.uuid4().hex[:6]}",
        account_id=account,
        amount=Decimal("75.00"),
        currency="USD",
        category="RETAIL",
        merchant_name="amazon",
        occurred_at=base_time,
    )
    v1 = FeatureExtractor.extract(tx_amazon, db_session)
    assert v1.is_new_vendor == 0

    # New visit to "Unknown Store" -> is_new_vendor == 1
    tx_new = Transaction(
        transaction_ref=f"TX-NEW-{uuid.uuid4().hex[:6]}",
        account_id=account,
        amount=Decimal("75.00"),
        currency="USD",
        category="RETAIL",
        merchant_name="Unknown Store",
        occurred_at=base_time,
    )
    v2 = FeatureExtractor.extract(tx_new, db_session)
    assert v2.is_new_vendor == 1


def test_feature_extractor_batch(db_session: Session) -> None:
    """Verifies batch extraction produces expected feature vectors for multiple transactions."""
    account = f"ACC-BATCH-{uuid.uuid4().hex[:8]}"
    base_time = datetime(2026, 9, 17, 10, 0, 0, tzinfo=UTC)

    txs = [
        Transaction(
            transaction_ref=f"TX-B-{i}-{uuid.uuid4().hex[:6]}",
            account_id=account,
            amount=Decimal(str(10.0 + i * 5)),
            currency="USD",
            category="GENERAL",
            occurred_at=base_time - timedelta(hours=i),
        )
        for i in range(5)
    ]

    vectors = FeatureExtractor.extract_batch(txs, db_session)
    assert len(vectors) == 5
    for vec in vectors:
        assert isinstance(vec, TransactionFeatureVector)
        assert len(vec.to_array()) == 10


def test_api_ingestion_persists_transaction_features(client, db_session: Session) -> None:
    """Verifies that single transaction ingestion automatically computes and persists features."""
    account = f"ACC-API-FEAT-{uuid.uuid4().hex[:6]}"
    tx_ref = f"TX-API-FEAT-{uuid.uuid4().hex[:6]}"

    resp = client.post(
        "/api/v1/transactions",
        json={
            "transaction_ref": tx_ref,
            "account_id": account,
            "amount": 250.75,
            "currency": "USD",
            "category": "HARDWARE",
            "merchant_name": "Best Buy",
            "occurred_at": "2026-09-17T15:45:00Z",
        },
    )
    assert resp.status_code == 201
    tx_id = uuid.UUID(resp.json()["id"])

    # Query transaction_features table to verify persistence
    features_record = db_session.scalar(
        select(TransactionFeatures).where(TransactionFeatures.transaction_id == tx_id)
    )

    assert features_record is not None
    assert features_record.transaction_id == tx_id
    assert features_record.amount_log == pytest.approx(round(math.log1p(250.75), 4), abs=0.001)
    assert features_record.hour_of_day == 15
    assert features_record.is_new_vendor == 1
    assert features_record.account_txn_count_7d == 0


def test_cascade_delete_removes_features(client, db_session: Session) -> None:
    """Verifies that deleting a transaction cascades and removes its feature vector."""
    account = f"ACC-CASCADE-{uuid.uuid4().hex[:6]}"
    tx_ref = f"TX-CASC-{uuid.uuid4().hex[:6]}"

    resp = client.post(
        "/api/v1/transactions",
        json={
            "transaction_ref": tx_ref,
            "account_id": account,
            "amount": 99.00,
            "currency": "USD",
            "category": "BOOKS",
            "occurred_at": "2026-09-17T12:00:00Z",
        },
    )
    assert resp.status_code == 201
    tx_id = uuid.UUID(resp.json()["id"])

    # Verify features record exists
    feat = db_session.scalar(
        select(TransactionFeatures).where(TransactionFeatures.transaction_id == tx_id)
    )
    assert feat is not None

    # Delete transaction
    tx = db_session.get(Transaction, tx_id)
    assert tx is not None
    db_session.delete(tx)
    db_session.commit()

    # Features record should be deleted via ON DELETE CASCADE
    feat_after = db_session.scalar(
        select(TransactionFeatures).where(TransactionFeatures.transaction_id == tx_id)
    )
    assert feat_after is None
