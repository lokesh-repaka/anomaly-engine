from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient


def test_tenant_header_validation(client: TestClient) -> None:
    """Tests X-Tenant-ID header validation regex, length limits, and default fallback."""
    # 1. Invalid tenant IDs return 422
    for bad_tenant in ["invalid@tenant", "tenant with spaces", "tenant#1", "a" * 65]:
        resp = client.get(
            "/api/v1/transactions",
            headers={"X-Tenant-ID": bad_tenant},
        )
        assert resp.status_code == 422, f"Expected 422 for invalid tenant ID '{bad_tenant}'"

    # 2. Valid tenant IDs succeed
    for valid_tenant in ["tenant-1", "TENANT_CORP", "acme_inc-99", "t1"]:
        resp = client.get(
            "/api/v1/transactions",
            headers={"X-Tenant-ID": valid_tenant},
        )
        assert resp.status_code == 200, f"Expected 200 for valid tenant ID '{valid_tenant}'"

    # 3. Missing or empty header defaults to default-tenant
    resp_default = client.get("/api/v1/transactions")
    assert resp_default.status_code == 200


def test_transaction_isolation_across_tenants(client: TestClient) -> None:
    """Verifies that transactions are partitioned by tenant_id and identical refs are allowed across tenants."""
    tenant_a = f"tenant-a-{uuid.uuid4().hex[:6]}"
    tenant_b = f"tenant-b-{uuid.uuid4().hex[:6]}"
    shared_ref = f"REF-SHARED-{uuid.uuid4().hex[:6]}"

    # Ingest transaction for Tenant A
    tx_a_payload = {
        "transaction_ref": shared_ref,
        "account_id": "ACC-A-001",
        "amount": "150.00",
        "currency": "USD",
        "category": "SUPPLIES",
        "occurred_at": "2026-03-01T10:00:00Z",
    }
    resp_a = client.post(
        "/api/v1/transactions", json=tx_a_payload, headers={"X-Tenant-ID": tenant_a}
    )
    assert resp_a.status_code == 201
    tx_a_id = resp_a.json()["id"]

    # Duplicate ref within SAME tenant must fail with 409
    resp_a_dup = client.post(
        "/api/v1/transactions", json=tx_a_payload, headers={"X-Tenant-ID": tenant_a}
    )
    assert resp_a_dup.status_code == 409

    # Same ref for DIFFERENT tenant (Tenant B) must succeed
    tx_b_payload = {
        "transaction_ref": shared_ref,
        "account_id": "ACC-B-001",
        "amount": "250.00",
        "currency": "USD",
        "category": "HARDWARE",
        "occurred_at": "2026-03-01T11:00:00Z",
    }
    resp_b = client.post(
        "/api/v1/transactions", json=tx_b_payload, headers={"X-Tenant-ID": tenant_b}
    )
    assert resp_b.status_code == 201
    tx_b_id = resp_b.json()["id"]

    # Tenant A list query: should see ONLY tx_a
    list_a = client.get("/api/v1/transactions", headers={"X-Tenant-ID": tenant_a})
    assert list_a.status_code == 200
    a_ids = [item["id"] for item in list_a.json()["items"]]
    assert tx_a_id in a_ids
    assert tx_b_id not in a_ids

    # Tenant B list query: should see ONLY tx_b
    list_b = client.get("/api/v1/transactions", headers={"X-Tenant-ID": tenant_b})
    assert list_b.status_code == 200
    b_ids = [item["id"] for item in list_b.json()["items"]]
    assert tx_b_id in b_ids
    assert tx_a_id not in b_ids

    # Cross-tenant direct GET: Tenant B cannot access Tenant A's transaction
    get_cross = client.get(f"/api/v1/transactions/{tx_a_id}", headers={"X-Tenant-ID": tenant_b})
    assert get_cross.status_code == 404


def test_rules_isolation_across_tenants(client: TestClient) -> None:
    """Verifies that detection rules created in Tenant A do NOT trigger anomalies on Tenant B transactions."""
    tenant_a = f"tenant-a-{uuid.uuid4().hex[:6]}"
    tenant_b = f"tenant-b-{uuid.uuid4().hex[:6]}"

    # Tenant A creates a rule with threshold $500
    rule_payload = {
        "name": f"Rule-Threshold-{uuid.uuid4().hex[:6]}",
        "rule_type": "THRESHOLD",
        "severity": "CRITICAL",
        "parameters": {"max_amount": 500.00},
        "is_active": True,
    }
    resp_rule = client.post("/api/v1/rules", json=rule_payload, headers={"X-Tenant-ID": tenant_a})
    assert resp_rule.status_code == 201
    rule_a_id = resp_rule.json()["id"]

    # Tenant B lists rules: should NOT see Tenant A's rule
    rules_b = client.get("/api/v1/rules", headers={"X-Tenant-ID": tenant_b})
    assert rules_b.status_code == 200
    assert not any(r["id"] == rule_a_id for r in rules_b.json())

    # Tenant B ingests a transaction of $1000: Rule A must NOT trigger!
    tx_b_payload = {
        "transaction_ref": f"TX-B-{uuid.uuid4().hex[:6]}",
        "account_id": "ACC-B-100",
        "amount": "1000.00",
        "currency": "USD",
        "category": "GENERAL",
        "occurred_at": "2026-03-01T12:00:00Z",
    }
    tx_b_resp = client.post(
        "/api/v1/transactions", json=tx_b_payload, headers={"X-Tenant-ID": tenant_b}
    )
    assert tx_b_resp.status_code == 201
    assert not any(a.get("rule_id") == rule_a_id for a in tx_b_resp.json().get("anomalies", []))

    # Tenant A ingests a transaction of $1000: Rule A MUST trigger!
    tx_a_payload = {
        "transaction_ref": f"TX-A-{uuid.uuid4().hex[:6]}",
        "account_id": "ACC-A-100",
        "amount": "1000.00",
        "currency": "USD",
        "category": "GENERAL",
        "occurred_at": "2026-03-01T12:00:00Z",
    }
    tx_a_resp = client.post(
        "/api/v1/transactions", json=tx_a_payload, headers={"X-Tenant-ID": tenant_a}
    )
    assert tx_a_resp.status_code == 201
    assert any(a.get("rule_id") == rule_a_id for a in tx_a_resp.json().get("anomalies", []))

    # Tenant B cannot delete or update Tenant A's rule
    del_resp = client.delete(f"/api/v1/rules/{rule_a_id}", headers={"X-Tenant-ID": tenant_b})
    assert del_resp.status_code == 404


def test_contracts_isolation_across_tenants(client: TestClient) -> None:
    """Verifies that vendor contracts created in Tenant A do not evaluate or affect Tenant B transactions."""
    tenant_a = f"tenant-a-{uuid.uuid4().hex[:6]}"
    tenant_b = f"tenant-b-{uuid.uuid4().hex[:6]}"
    vendor_id = f"VENDOR-{uuid.uuid4().hex[:6]}"

    now = datetime.now(UTC)
    # Tenant A registers contract with price limit of $200
    contract_payload = {
        "vendor_id": vendor_id,
        "account_id": "ACC-SHARED",
        "name": "Master Cloud Agreement",
        "effective_from": (now - timedelta(days=10)).isoformat(),
        "effective_to": (now + timedelta(days=350)).isoformat(),
        "is_active": True,
        "clauses": [
            {
                "clause_type": "MAX_AMOUNT",
                "parameter_name": "max_spend",
                "parameter_value": "200.00",
                "severity": "HIGH",
            }
        ],
    }
    c_resp = client.post(
        "/api/v1/contracts", json=contract_payload, headers={"X-Tenant-ID": tenant_a}
    )
    assert c_resp.status_code == 201
    contract_a_id = c_resp.json()["id"]

    # Tenant B ingests a transaction violating the $200 max amount for same vendor/account
    tx_b_payload = {
        "transaction_ref": f"TX-B-{uuid.uuid4().hex[:6]}",
        "account_id": "ACC-SHARED",
        "amount": "999.00",
        "currency": "USD",
        "category": "CLOUD",
        "occurred_at": now.isoformat(),
        "metadata": {"vendor_id": vendor_id},
    }
    tx_b_resp = client.post(
        "/api/v1/transactions", json=tx_b_payload, headers={"X-Tenant-ID": tenant_b}
    )
    assert tx_b_resp.status_code == 201
    # Tenant B has no contracts, so 0 contract anomalies
    assert not any(a["detection_method"] == "CONTRACT" for a in tx_b_resp.json()["anomalies"])

    # Tenant A ingests the same violation: MUST trigger CONTRACT anomaly
    tx_a_payload = {
        "transaction_ref": f"TX-A-{uuid.uuid4().hex[:6]}",
        "account_id": "ACC-SHARED",
        "amount": "999.00",
        "currency": "USD",
        "category": "CLOUD",
        "occurred_at": now.isoformat(),
        "metadata": {"vendor_id": vendor_id},
    }
    tx_a_resp = client.post(
        "/api/v1/transactions", json=tx_a_payload, headers={"X-Tenant-ID": tenant_a}
    )
    assert tx_a_resp.status_code == 201
    assert any(a["detection_method"] == "CONTRACT" for a in tx_a_resp.json()["anomalies"])

    # Tenant B cannot access or modify Tenant A's contract
    get_c = client.get(f"/api/v1/contracts/{contract_a_id}", headers={"X-Tenant-ID": tenant_b})
    assert get_c.status_code == 404


def test_anomalies_and_webhooks_isolation(client: TestClient) -> None:
    """Verifies that anomaly queues, triage, and webhooks are strictly partitioned by tenant."""
    tenant_a = f"tenant-a-{uuid.uuid4().hex[:6]}"
    tenant_b = f"tenant-b-{uuid.uuid4().hex[:6]}"

    # Register webhook for Tenant A
    wh_resp = client.post(
        "/api/v1/webhooks",
        json={"url": "https://example.com/tenant-a-webhook", "description": "Tenant A Alerts"},
        headers={"X-Tenant-ID": tenant_a},
    )
    assert wh_resp.status_code == 201
    wh_a_id = wh_resp.json()["id"]

    # Tenant B cannot see Tenant A's webhook
    wh_list_b = client.get("/api/v1/webhooks", headers={"X-Tenant-ID": tenant_b})
    assert wh_list_b.status_code == 200
    assert not any(w["id"] == wh_a_id for w in wh_list_b.json())

    # Create rule in Tenant A to generate anomaly
    r_resp = client.post(
        "/api/v1/rules",
        json={
            "name": f"Rule-A-{uuid.uuid4().hex[:6]}",
            "rule_type": "THRESHOLD",
            "severity": "HIGH",
            "parameters": {"max_amount": 100.00},
        },
        headers={"X-Tenant-ID": tenant_a},
    )
    assert r_resp.status_code == 201

    # Ingest anomalous transaction in Tenant A
    tx_resp = client.post(
        "/api/v1/transactions",
        json={
            "transaction_ref": f"TX-ANOM-{uuid.uuid4().hex[:6]}",
            "account_id": "ACC-01",
            "amount": "500.00",
            "currency": "USD",
            "category": "TEST",
            "occurred_at": "2026-03-01T12:00:00Z",
        },
        headers={"X-Tenant-ID": tenant_a},
    )
    anomalies = tx_resp.json()["anomalies"]
    assert len(anomalies) > 0
    anomaly_id = anomalies[0]["id"]

    # Tenant B cannot view or triage Tenant A's anomaly
    get_anom_b = client.get(f"/api/v1/anomalies/{anomaly_id}", headers={"X-Tenant-ID": tenant_b})
    assert get_anom_b.status_code == 404

    triage_b = client.patch(
        f"/api/v1/anomalies/{anomaly_id}/triage",
        json={"decision": "CONFIRMED", "reviewer": "officer_b"},
        headers={"X-Tenant-ID": tenant_b},
    )
    assert triage_b.status_code == 404

    # Tenant A CAN triage
    triage_a = client.patch(
        f"/api/v1/anomalies/{anomaly_id}/triage",
        json={"decision": "CONFIRMED", "reviewer": "officer_a"},
        headers={"X-Tenant-ID": tenant_a},
    )
    assert triage_a.status_code == 200
    assert triage_a.json()["status"] == "CONFIRMED"


def test_reevaluation_isolation_across_tenants(client: TestClient) -> None:
    """Verifies that retroactive re-evaluation scans only transactions and rules belonging to the calling tenant."""
    tenant_a = f"tenant-a-{uuid.uuid4().hex[:6]}"
    tenant_b = f"tenant-b-{uuid.uuid4().hex[:6]}"

    # Tenant A creates rule
    r_resp = client.post(
        "/api/v1/rules",
        json={
            "name": f"Rule-Reeval-{uuid.uuid4().hex[:6]}",
            "rule_type": "THRESHOLD",
            "severity": "HIGH",
            "parameters": {"max_amount": 100.00},
            "is_active": True,
        },
        headers={"X-Tenant-ID": tenant_a},
    )
    assert r_resp.status_code == 201

    # Ingest historical transaction for Tenant A
    tx_resp = client.post(
        "/api/v1/transactions",
        json={
            "transaction_ref": f"TX-REEVAL-{uuid.uuid4().hex[:6]}",
            "account_id": "ACC-REEVAL",
            "amount": "999.00",
            "currency": "USD",
            "category": "TEST",
            "occurred_at": datetime.now(UTC).isoformat(),
        },
        headers={"X-Tenant-ID": tenant_a},
    )
    assert tx_resp.status_code == 201

    # Tenant B triggers re-evaluation: should scan 0 transactions and find 0 anomalies
    reeval_b = client.post(
        "/api/v1/detection/re-evaluate",
        json={"lookback_days": 30, "dry_run": True},
        headers={"X-Tenant-ID": tenant_b},
    )
    assert reeval_b.status_code == 200
    assert reeval_b.json()["transactions_scanned"] == 0
    assert reeval_b.json()["anomalies_flagged"] == 0

    # Tenant A triggers re-evaluation: should scan Tenant A transactions
    reeval_a = client.post(
        "/api/v1/detection/re-evaluate",
        json={"lookback_days": 30, "dry_run": True},
        headers={"X-Tenant-ID": tenant_a},
    )
    assert reeval_a.status_code == 200
    assert reeval_a.json()["transactions_scanned"] >= 1
