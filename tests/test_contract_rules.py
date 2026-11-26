from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import TYPE_CHECKING

from src.core.constants import ClauseType, DetectionMethod, Severity
from src.models.contract import Contract, ContractClause
from src.models.transaction import Transaction
from src.rules.contract import evaluate_contracts_for_transaction
from src.services.detection_pipeline import DetectionPipeline

if TYPE_CHECKING:
    from fastapi.testclient import TestClient
    from sqlalchemy.orm import Session


def _setup_test_contract(
    db: Session,
    vendor_id: str,
    account_id: str | None = None,
    is_active: bool = True,
    effective_days_ago: int = 10,
    expires_in_days: int = 100,
    clauses: list[ContractClause] | None = None,
) -> Contract:
    now = datetime.now(UTC)
    contract = Contract(
        id=uuid.uuid4(),
        name=f"Contract for {vendor_id}",
        vendor_id=vendor_id,
        account_id=account_id,
        effective_from=now - timedelta(days=effective_days_ago),
        effective_to=now + timedelta(days=expires_in_days),
        is_active=is_active,
    )
    if clauses:
        contract.clauses = clauses
    db.add(contract)
    db.commit()
    db.refresh(contract)
    return contract


def test_contract_clause_max_amount_violation(db_session: Session) -> None:
    contract = _setup_test_contract(
        db_session,
        vendor_id="vendor-cloud-host",
        account_id="acc-100",
        clauses=[
            ContractClause(
                id=uuid.uuid4(),
                clause_type=ClauseType.MAX_AMOUNT.value,
                parameter_name="max_amount",
                parameter_value=Decimal("5000.00"),
                severity=Severity.HIGH.value,
            )
        ],
    )

    # 1. Transaction exceeding contract ceiling
    tx_over = Transaction(
        id=uuid.uuid4(),
        transaction_ref="tx-over-01",
        account_id="acc-100",
        merchant_name="vendor-cloud-host",
        amount=Decimal("7500.00"),
        category="INFRASTRUCTURE",
        occurred_at=datetime.now(UTC),
    )

    results = evaluate_contracts_for_transaction(tx_over, db_session)
    assert len(results) == 1
    res = results[0]
    assert res.detection_method == DetectionMethod.CONTRACT.value
    assert res.severity == Severity.HIGH.value
    assert res.details["violation"] == "MAX_AMOUNT_EXCEEDED"
    assert res.details["excess_amount"] == 2500.00
    assert res.details["contract_id"] == str(contract.id)

    # 2. Transaction within contract ceiling
    tx_under = Transaction(
        id=uuid.uuid4(),
        transaction_ref="tx-under-01",
        account_id="acc-100",
        merchant_name="vendor-cloud-host",
        amount=Decimal("4500.00"),
        category="INFRASTRUCTURE",
        occurred_at=datetime.now(UTC),
    )
    assert len(evaluate_contracts_for_transaction(tx_under, db_session)) == 0


def test_contract_clause_unit_price_and_discount_violations(db_session: Session) -> None:
    _setup_test_contract(
        db_session,
        vendor_id="vendor-hardware-ltd",
        account_id="acc-hardware",
        clauses=[
            ContractClause(
                id=uuid.uuid4(),
                clause_type=ClauseType.MAX_UNIT_PRICE.value,
                parameter_name="max_unit_price",
                parameter_value=Decimal("1200.00"),
                severity=Severity.HIGH.value,
            ),
            ContractClause(
                id=uuid.uuid4(),
                clause_type=ClauseType.DISCOUNT_RATE.value,
                parameter_name="min_discount",
                parameter_value=Decimal("0.10"),
                severity=Severity.MEDIUM.value,
            ),
        ],
    )

    # Unit price exceeds agreed $1200, and discount rate 0.05 is below agreed 0.10
    tx = Transaction(
        id=uuid.uuid4(),
        transaction_ref="tx-hw-01",
        account_id="acc-hardware",
        merchant_name="vendor-hardware-ltd",
        amount=Decimal("1500.00"),
        category="EQUIPMENT",
        metadata={"unit_price": 1450.00, "discount_rate": 0.05},
        occurred_at=datetime.now(UTC),
    )

    results = evaluate_contracts_for_transaction(tx, db_session)
    assert len(results) == 2
    violations = {r.details["violation"] for r in results}
    assert "MAX_UNIT_PRICE_EXCEEDED" in violations
    assert "REQUIRED_DISCOUNT_NOT_APPLIED" in violations


def test_contract_date_boundary_and_inactive_contracts(db_session: Session) -> None:
    now = datetime.now(UTC)
    # Expired contract
    _setup_test_contract(
        db_session,
        vendor_id="vendor-expired",
        account_id="acc-dates",
        effective_days_ago=100,
        expires_in_days=-10,  # Expired 10 days ago
        clauses=[
            ContractClause(
                id=uuid.uuid4(),
                clause_type=ClauseType.MAX_AMOUNT.value,
                parameter_name="limit",
                parameter_value=Decimal("100.00"),
            )
        ],
    )
    # Inactive contract
    _setup_test_contract(
        db_session,
        vendor_id="vendor-inactive",
        account_id="acc-dates",
        is_active=False,
        clauses=[
            ContractClause(
                id=uuid.uuid4(),
                clause_type=ClauseType.MAX_AMOUNT.value,
                parameter_name="limit",
                parameter_value=Decimal("100.00"),
            )
        ],
    )

    tx_expired = Transaction(
        id=uuid.uuid4(),
        transaction_ref="tx-exp",
        account_id="acc-dates",
        merchant_name="vendor-expired",
        amount=Decimal("500.00"),
        category="SERVICES",
        occurred_at=now,
    )
    assert len(evaluate_contracts_for_transaction(tx_expired, db_session)) == 0

    tx_inactive = Transaction(
        id=uuid.uuid4(),
        transaction_ref="tx-inact",
        account_id="acc-dates",
        merchant_name="vendor-inactive",
        amount=Decimal("500.00"),
        category="SERVICES",
        occurred_at=now,
    )
    assert len(evaluate_contracts_for_transaction(tx_inactive, db_session)) == 0


def test_detection_pipeline_orchestrates_contract_anomalies(db_session: Session) -> None:
    _setup_test_contract(
        db_session,
        vendor_id="vendor-saas-enterprise",
        account_id="acc-saas-01",
        clauses=[
            ContractClause(
                id=uuid.uuid4(),
                clause_type=ClauseType.MAX_AMOUNT.value,
                parameter_name="cap",
                parameter_value=Decimal("10000.00"),
                severity=Severity.CRITICAL.value,
            )
        ],
    )

    tx = Transaction(
        id=uuid.uuid4(),
        transaction_ref="tx-pipeline-contract-01",
        account_id="acc-saas-01",
        merchant_name="vendor-saas-enterprise",
        amount=Decimal("12500.00"),
        category="SOFTWARE",
        occurred_at=datetime.now(UTC),
    )

    pipeline = DetectionPipeline(fail_open=True)
    result = pipeline.evaluate(tx, db_session)

    assert len(result.contract_results) == 1
    assert DetectionMethod.CONTRACT.value in result.detection_methods_triggered
    contract_anomalies = [
        a for a in result.anomalies if a.detection_method == DetectionMethod.CONTRACT.value
    ]
    assert len(contract_anomalies) == 1
    assert contract_anomalies[0].severity == Severity.CRITICAL.value


def test_e2e_api_ingestion_creates_contract_anomaly(client: TestClient) -> None:
    # 1. Create a contract via API
    now = datetime.now(UTC)
    contract_payload = {
        "name": "E2E Cloud Computing Agreement",
        "vendor_id": "vendor-e2e-cloud",
        "account_id": "acc-e2e-client",
        "effective_from": (now - timedelta(days=5)).isoformat(),
        "effective_to": (now + timedelta(days=180)).isoformat(),
        "is_active": True,
        "clauses": [
            {
                "clause_type": "MAX_AMOUNT",
                "parameter_name": "max_per_txn",
                "parameter_value": "3000.00",
                "severity": "HIGH",
            }
        ],
    }
    c_resp = client.post("/api/v1/contracts", json=contract_payload)
    assert c_resp.status_code == 201

    # 2. Ingest transaction violating the contract limit
    tx_payload = {
        "transaction_ref": f"tx-e2e-contract-{uuid.uuid4().hex[:6]}",
        "account_id": "acc-e2e-client",
        "amount": 4200.00,
        "category": "INFRASTRUCTURE",
        "merchant_name": "vendor-e2e-cloud",
        "occurred_at": now.isoformat(),
    }
    tx_resp = client.post("/api/v1/transactions", json=tx_payload)
    assert tx_resp.status_code == 201
    tx_data = tx_resp.json()

    # Verify anomaly detected and tagged as CONTRACT
    assert tx_data["anomalies_detected"] >= 1
    anomalies = tx_data["anomalies"]
    contract_anomaly = next(
        (a for a in anomalies if a["detection_method"] == DetectionMethod.CONTRACT.value), None
    )
    assert contract_anomaly is not None
    assert contract_anomaly["severity"] == Severity.HIGH.value
    assert contract_anomaly["details"]["violation"] == "MAX_AMOUNT_EXCEEDED"
