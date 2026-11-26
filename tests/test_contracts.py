from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import TYPE_CHECKING

import pytest

from src.core.constants import ClauseType, Severity
from src.core.errors import ConflictError, NotFoundError
from src.schemas.contract import (
    ContractClauseCreate,
    ContractCreate,
    ContractUpdate,
)
from src.services.contract_service import ContractService

if TYPE_CHECKING:
    from fastapi.testclient import TestClient
    from sqlalchemy.orm import Session


def test_contract_create_and_retrieve(db_session: Session) -> None:
    now = datetime.now(UTC)
    payload = ContractCreate(
        name="AWS Enterprise Agreement",
        vendor_id="vendor-aws-01",
        account_id="acc-ops-prod",
        effective_from=now - timedelta(days=10),
        effective_to=now + timedelta(days=350),
        is_active=True,
        clauses=[
            ContractClauseCreate(
                clause_type=ClauseType.MAX_AMOUNT,
                parameter_name="max_spend",
                parameter_value=Decimal("25000.00"),
                severity=Severity.HIGH,
            ),
            ContractClauseCreate(
                clause_type=ClauseType.DISCOUNT_RATE,
                parameter_name="min_discount",
                parameter_value=Decimal("0.15"),
                severity=Severity.MEDIUM,
            ),
        ],
    )

    contract = ContractService.create_contract(db_session, payload)
    assert contract.id is not None
    assert contract.name == "AWS Enterprise Agreement"
    assert len(contract.clauses) == 2

    # Retrieve by ID
    retrieved = ContractService.get_contract(db_session, contract.id)
    assert retrieved.id == contract.id
    assert len(retrieved.clauses) == 2


def test_contract_overlapping_period_conflict_rejected(db_session: Session) -> None:
    now = datetime.now(UTC)
    payload1 = ContractCreate(
        name="Salesforce Agreement 2026",
        vendor_id="vendor-salesforce",
        account_id="acc-sales",
        effective_from=now,
        effective_to=now + timedelta(days=180),
        is_active=True,
        clauses=[],
    )
    ContractService.create_contract(db_session, payload1)

    # Overlapping window for same vendor and account
    payload2 = ContractCreate(
        name="Salesforce Duplicate Agreement",
        vendor_id="vendor-salesforce",
        account_id="acc-sales",
        effective_from=now + timedelta(days=30),
        effective_to=now + timedelta(days=210),
        is_active=True,
        clauses=[],
    )

    with pytest.raises(ConflictError) as exc_info:
        ContractService.create_contract(db_session, payload2)

    assert exc_info.value.code == "CONTRACT_OVERLAP"
    assert "Salesforce Agreement 2026" in exc_info.value.detail


def test_contract_different_vendor_or_account_allows_same_period(db_session: Session) -> None:
    now = datetime.now(UTC)
    # Vendor A
    ContractService.create_contract(
        db_session,
        ContractCreate(
            name="Vendor A",
            vendor_id="vendor-a",
            account_id="acc-common",
            effective_from=now,
            effective_to=now + timedelta(days=100),
        ),
    )

    # Vendor B in same period and account
    c2 = ContractService.create_contract(
        db_session,
        ContractCreate(
            name="Vendor B",
            vendor_id="vendor-b",
            account_id="acc-common",
            effective_from=now,
            effective_to=now + timedelta(days=100),
        ),
    )
    assert c2.id is not None


def test_contract_list_filters_and_pagination(db_session: Session) -> None:
    now = datetime.now(UTC)
    v_id = f"vendor-multi-{uuid.uuid4().hex[:6]}"
    for i in range(3):
        ContractService.create_contract(
            db_session,
            ContractCreate(
                name=f"Contract {i}",
                vendor_id=v_id,
                effective_from=now + timedelta(days=i * 50),
                effective_to=now + timedelta(days=(i + 1) * 50 - 1),
                is_active=(i % 2 == 0),
            ),
        )

    contracts, total = ContractService.list_contracts(
        db_session, vendor_id=v_id, page=1, page_size=10
    )
    assert total == 3

    assert len(contracts) == 3

    # Filter by active
    active_contracts, active_total = ContractService.list_contracts(
        db_session, vendor_id=v_id, is_active=True
    )
    assert active_total == 2
    assert len(active_contracts) == 2


def test_contract_update_and_delete_lifecycle(db_session: Session) -> None:
    now = datetime.now(UTC)
    contract = ContractService.create_contract(
        db_session,
        ContractCreate(
            name="Temp Vendor Agreement",
            vendor_id="vendor-temp",
            effective_from=now,
            effective_to=now + timedelta(days=30),
            clauses=[
                ContractClauseCreate(
                    clause_type=ClauseType.MAX_AMOUNT,
                    parameter_name="limit",
                    parameter_value=Decimal("1000.00"),
                )
            ],
        ),
    )

    # Update name and deactivate
    updated = ContractService.update_contract(
        db_session,
        contract.id,
        ContractUpdate(name="Renamed Agreement", is_active=False),
    )
    assert updated.name == "Renamed Agreement"
    assert updated.is_active is False

    # Delete
    ContractService.delete_contract(db_session, contract.id)

    with pytest.raises(NotFoundError):
        ContractService.get_contract(db_session, contract.id)


def test_contract_api_crud_flow(client: TestClient) -> None:
    now = datetime.now(UTC)
    # Create via REST API
    payload = {
        "name": "Datadog Observability Contract",
        "vendor_id": "vendor-datadog-api",
        "account_id": "acc-infra-01",
        "effective_from": (now - timedelta(days=5)).isoformat(),
        "effective_to": (now + timedelta(days=360)).isoformat(),
        "is_active": True,
        "clauses": [
            {
                "clause_type": "MAX_AMOUNT",
                "parameter_name": "monthly_ceiling",
                "parameter_value": "15000.00",
                "severity": "CRITICAL",
            }
        ],
    }

    create_resp = client.post("/api/v1/contracts", json=payload)
    assert create_resp.status_code == 201
    contract_data = create_resp.json()
    contract_id = contract_data["id"]
    assert contract_data["name"] == "Datadog Observability Contract"
    assert len(contract_data["clauses"]) == 1

    # Get by ID
    get_resp = client.get(f"/api/v1/contracts/{contract_id}")
    assert get_resp.status_code == 200
    assert get_resp.json()["id"] == contract_id

    # List
    list_resp = client.get("/api/v1/contracts?vendor_id=vendor-datadog-api")
    assert list_resp.status_code == 200
    assert list_resp.json()["pagination"]["total"] >= 1

    # Update
    patch_resp = client.patch(
        f"/api/v1/contracts/{contract_id}",
        json={"is_active": False},
    )
    assert patch_resp.status_code == 200
    assert patch_resp.json()["is_active"] is False

    # Delete
    del_resp = client.delete(f"/api/v1/contracts/{contract_id}")
    assert del_resp.status_code == 204

    # Confirm 404 after delete
    assert client.get(f"/api/v1/contracts/{contract_id}").status_code == 404
