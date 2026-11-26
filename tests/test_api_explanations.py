from __future__ import annotations

import uuid
from collections.abc import Generator
from datetime import UTC, datetime
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from src.core.llm.mock import MockLLMClient
from src.models.anomaly import Anomaly
from src.models.rule import Rule
from src.models.transaction import Transaction
from src.services.explanation_cache import explanation_cache
from src.services.explanation_service import ExplanationService


@pytest.fixture
def clean_cache() -> Generator[None, None, None]:
    """Ensures in-memory explanation cache is clean before and after each test."""
    explanation_cache.clear()
    yield
    explanation_cache.clear()


@pytest.fixture
def seed_test_anomaly(db_session: Session) -> tuple[Transaction, Anomaly, Rule]:
    rule = Rule(
        name="High Value Cap",
        rule_type="THRESHOLD",
        parameters={"threshold": 10000.0, "category": "ELECTRONICS"},
        severity="CRITICAL",
        is_active=True,
    )
    db_session.add(rule)
    db_session.flush()

    txn = Transaction(
        transaction_ref=f"TXN-EXP-{uuid.uuid4().hex[:8]}",
        account_id="ACC-CORP-99",
        amount=Decimal("15500.00"),
        currency="USD",
        merchant_name="Apple Enterprise",
        category="ELECTRONICS",
        occurred_at=datetime.now(UTC),
    )
    db_session.add(txn)
    db_session.flush()

    anomaly = Anomaly(
        transaction_id=txn.id,
        rule_id=rule.id,
        account_id=txn.account_id,
        severity="CRITICAL",
        detection_method="RULE",
        details={
            "rule_type": "THRESHOLD",
            "threshold": 10000.0,
            "rule_name": rule.name,
            "category": "ELECTRONICS",
        },
    )
    db_session.add(anomaly)
    db_session.commit()
    db_session.refresh(anomaly)
    return txn, anomaly, rule


def test_post_anomaly_explain_on_demand_success(
    client: TestClient,
    seed_test_anomaly: tuple[Transaction, Anomaly, Rule],
    clean_cache: None,
) -> None:
    _, anomaly, _ = seed_test_anomaly

    # 1. Check explanation is not yet generated
    res_get = client.get(f"/api/v1/anomalies/{anomaly.id}/explanation")
    assert res_get.status_code == 404
    assert res_get.json()["code"] == "EXPLANATION_NOT_FOUND"

    # 2. Trigger on-demand explanation
    res_post = client.post(
        f"/api/v1/anomalies/{anomaly.id}/explain",
        json={"force_regenerate": False},
    )
    assert res_post.status_code == 200
    data = res_post.json()

    assert data["anomaly_id"] == str(anomaly.id)
    assert data["cached"] is False
    assert len(data["explanation_text"]) > 0
    assert data["risk_assessment"] in ["CRITICAL", "HIGH", "MEDIUM", "LOW"]
    assert data["recommended_action"] != ""
    assert data["provider"] in ["MOCK", "TENSORZERO", "GEMINI", "GROQ"]
    assert len(data["cache_key"]) == 64
    assert data["prompt_tokens"] is not None and data["prompt_tokens"] > 0
    assert data["completion_tokens"] is not None and data["completion_tokens"] > 0

    # 3. Repeat call without force_regenerate -> served from direct cache
    res_repeat = client.post(
        f"/api/v1/anomalies/{anomaly.id}/explain",
        json={"force_regenerate": False},
    )
    assert res_repeat.status_code == 200
    repeat_data = res_repeat.json()
    assert repeat_data["id"] == data["id"]
    assert repeat_data["cached"] is True
    assert repeat_data["explanation_text"] == data["explanation_text"]

    # 4. Repeat call with force_regenerate=True -> cache bypassed
    res_force = client.post(
        f"/api/v1/anomalies/{anomaly.id}/explain",
        json={"force_regenerate": True},
    )
    assert res_force.status_code == 200
    force_data = res_force.json()
    assert force_data["cached"] is False

    # 5. GET /anomalies/{id}/explanation now returns 200
    res_get_after = client.get(f"/api/v1/anomalies/{anomaly.id}/explanation")
    assert res_get_after.status_code == 200
    assert res_get_after.json()["id"] == data["id"]

    # 6. GET /anomalies/{id} detail view contains explanation object
    res_detail = client.get(f"/api/v1/anomalies/{anomaly.id}")
    assert res_detail.status_code == 200
    detail_data = res_detail.json()
    assert detail_data["explanation"] is not None
    assert detail_data["explanation"]["id"] == data["id"]


def test_pattern_caching_across_identical_violations(
    client: TestClient,
    db_session: Session,
    clean_cache: None,
) -> None:
    rule = Rule(
        name="Universal Cap",
        rule_type="THRESHOLD",
        parameters={"threshold": 5000.0, "category": "TRAVEL"},
        severity="HIGH",
        is_active=True,
    )
    db_session.add(rule)
    db_session.flush()

    now = datetime.now(UTC)
    txn_a = Transaction(
        transaction_ref="TXN-A-1",
        account_id="ACC-1",
        amount=Decimal("6000.00"),
        currency="USD",
        category="TRAVEL",
        occurred_at=now,
    )
    txn_b = Transaction(
        transaction_ref="TXN-B-2",
        account_id="ACC-2",
        amount=Decimal("7500.00"),
        currency="USD",
        category="TRAVEL",
        occurred_at=now,
    )
    db_session.add_all([txn_a, txn_b])
    db_session.flush()

    details_payload = {
        "rule_type": "THRESHOLD",
        "threshold": 5000.0,
        "rule_name": rule.name,
        "category": "TRAVEL",
    }
    anomaly_a = Anomaly(
        transaction_id=txn_a.id,
        rule_id=rule.id,
        account_id=txn_a.account_id,
        severity="HIGH",
        detection_method="RULE",
        details=details_payload,
    )
    anomaly_b = Anomaly(
        transaction_id=txn_b.id,
        rule_id=rule.id,
        account_id=txn_b.account_id,
        severity="HIGH",
        detection_method="RULE",
        details=details_payload,
    )
    db_session.add_all([anomaly_a, anomaly_b])
    db_session.commit()

    # Explain anomaly A -> Miss (generates via LLM)
    res_a = client.post(
        f"/api/v1/anomalies/{anomaly_a.id}/explain",
        json={"force_regenerate": False},
    )
    assert res_a.status_code == 200
    data_a = res_a.json()
    assert data_a["cached"] is False

    # Explain anomaly B -> Shares identical cache_key -> Served from pattern cache!
    res_b = client.post(
        f"/api/v1/anomalies/{anomaly_b.id}/explain",
        json={"force_regenerate": False},
    )
    assert res_b.status_code == 200
    data_b = res_b.json()
    assert data_b["cached"] is True
    assert data_b["cache_key"] == data_a["cache_key"]
    assert data_b["explanation_text"] == data_a["explanation_text"]
    assert data_b["anomaly_id"] == str(anomaly_b.id)


def test_explain_nonexistent_anomaly_returns_404(client: TestClient) -> None:
    random_id = uuid.uuid4()
    res = client.post(f"/api/v1/anomalies/{random_id}/explain", json={"force_regenerate": False})
    assert res.status_code == 404
    assert res.json()["code"] == "ANOMALY_NOT_FOUND"


@pytest.mark.asyncio
async def test_llm_client_error_returns_502(
    db_session: Session,
    seed_test_anomaly: tuple[Transaction, Anomaly, Rule],
) -> None:
    _, anomaly, _ = seed_test_anomaly
    failing_client = MockLLMClient(simulate_error=True)

    with pytest.raises(Exception) as exc_info:
        await ExplanationService.get_or_generate_explanation(
            session=db_session,
            anomaly_id=anomaly.id,
            llm_client=failing_client,
        )
    assert "MOCK_LLM_FAILURE" in str(exc_info.value) or hasattr(exc_info.value, "code")

    # Verify database state was not corrupted
    db_session.refresh(anomaly)
    assert anomaly.explanation is None


def test_background_explanation_for_critical_anomalies(
    client: TestClient,
    db_session: Session,
    clean_cache: None,
) -> None:
    # 1. Register a CRITICAL rule
    rule = Rule(
        name="Emergency Threshold Cap",
        rule_type="THRESHOLD",
        parameters={"max_amount": 5000.00},
        severity="CRITICAL",
        is_active=True,
    )
    db_session.add(rule)
    db_session.commit()

    # 2. Ingest transaction violating the rule
    payload = {
        "transaction_ref": f"TXN-CRIT-{uuid.uuid4().hex[:8]}",
        "account_id": "ACC-CRIT-01",
        "amount": 9500.00,
        "currency": "USD",
        "merchant_name": "Luxury Motors",
        "category": "TRANSPORT",
        "occurred_at": datetime.now(UTC).isoformat(),
    }
    res = client.post("/api/v1/transactions", json=payload)
    assert res.status_code == 201

    # 3. Retrieve the generated anomaly
    res_list = client.get("/api/v1/anomalies?account_id=ACC-CRIT-01")
    assert res_list.status_code == 200
    items = res_list.json()["items"]
    assert len(items) >= 1
    anomaly_id = items[0]["id"]

    # 4. In FastAPI TestClient, BackgroundTasks run during request teardown.
    # Verify the explanation was generated automatically in the background!
    res_exp = client.get(f"/api/v1/anomalies/{anomaly_id}/explanation")
    assert res_exp.status_code == 200
    exp_data = res_exp.json()
    assert exp_data["anomaly_id"] == str(anomaly_id)
    assert exp_data["provider"] in ["MOCK", "TENSORZERO", "GEMINI", "GROQ"]
    assert exp_data["risk_assessment"] in ["CRITICAL", "HIGH", "MEDIUM", "LOW"]
