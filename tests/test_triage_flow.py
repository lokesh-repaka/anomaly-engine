from __future__ import annotations

from fastapi.testclient import TestClient


def test_e2e_triage_lifecycle_and_precision_stats(client: TestClient) -> None:
    """Task 5.3 / Acceptance Criteria 7 & 8:
    Verifies the complete triage workflow:
    1. Anomaly detection produces OPEN anomalies.
    2. Reviewer submits triage decisions (CONFIRMED and DISMISSED).
    3. Status transitions and feedback audit trails are persisted.
    4. Re-triage attempts on processed anomalies are rejected with 409 Conflict.
    5. Rule precision rate is calculated accurately from triage history.
    """
    # 1. Register active rule
    rule_resp = client.post(
        "/api/v1/rules",
        json={
            "name": "Triage Flow Spend Rule",
            "description": "Flags transactions exceeding $5,000",
            "rule_type": "THRESHOLD",
            "severity": "HIGH",
            "parameters": {"max_amount": 5000.00},
            "is_active": True,
        },
    )
    assert rule_resp.status_code == 201
    rule_id = rule_resp.json()["id"]

    # 2. Ingest 4 transactions exceeding threshold to produce 4 OPEN anomalies
    anomaly_ids: list[str] = []
    for i in range(1, 5):
        txn_resp = client.post(
            "/api/v1/transactions",
            json={
                "transaction_ref": f"TXN-TRIAGE-FLOW-{i:02d}",
                "account_id": f"ACC-TRIAGE-{i:02d}",
                "amount": 6000.00 + (i * 500),
                "currency": "USD",
                "category": "OPERATIONS",
                "occurred_at": f"2026-09-16T12:{i:02d}:00Z",
            },
        )
        assert txn_resp.status_code == 201
        data = txn_resp.json()
        assert data["anomalies_detected"] == 1
        anomaly_ids.append(data["anomalies"][0]["id"])

    assert len(anomaly_ids) == 4

    # 3. Check initial stats (all 4 OPEN, 0 evaluated)
    stats_initial = client.get(f"/api/v1/rules/{rule_id}/stats").json()
    assert stats_initial["total_triggered"] == 4
    assert stats_initial["open_count"] == 4
    assert stats_initial["confirmed_count"] == 0
    assert stats_initial["dismissed_count"] == 0
    assert stats_initial["precision_rate"] == 0.0

    # 4. Triage Anomaly 1 -> CONFIRMED
    triage1_resp = client.patch(
        f"/api/v1/anomalies/{anomaly_ids[0]}/triage",
        json={
            "decision": "CONFIRMED",
            "reviewer": "sarah_analyst",
            "notes": "Confirmed unauthorized expense with department head.",
        },
    )
    assert triage1_resp.status_code == 200
    t1_data = triage1_resp.json()
    assert t1_data["id"] == anomaly_ids[0]
    assert t1_data["status"] == "CONFIRMED"
    assert t1_data["feedback"]["decision"] == "CONFIRMED"
    assert t1_data["feedback"]["reviewer"] == "sarah_analyst"
    assert "Confirmed unauthorized" in t1_data["feedback"]["notes"]

    # 5. Triage Anomaly 2 -> CONFIRMED
    triage2_resp = client.patch(
        f"/api/v1/anomalies/{anomaly_ids[1]}/triage",
        json={
            "decision": "CONFIRMED",
            "reviewer": "michael_lead",
            "notes": "Malicious duplicate transaction detected.",
        },
    )
    assert triage2_resp.status_code == 200
    assert triage2_resp.json()["status"] == "CONFIRMED"

    # 6. Triage Anomaly 3 -> DISMISSED (False Positive)
    triage3_resp = client.patch(
        f"/api/v1/anomalies/{anomaly_ids[2]}/triage",
        json={
            "decision": "DISMISSED",
            "reviewer": "sarah_analyst",
            "notes": "Pre-approved annual software contract renewal.",
        },
    )
    assert triage3_resp.status_code == 200
    assert triage3_resp.json()["status"] == "DISMISSED"

    # Anomaly 4 intentionally left OPEN

    # 7. Verify Rule Stats / Precision Rate (Acceptance Criteria 8)
    # Total evaluated = 2 CONFIRMED + 1 DISMISSED = 3
    # Precision = 2 / 3 = 0.6667
    stats_eval = client.get(f"/api/v1/rules/{rule_id}/stats").json()
    assert stats_eval["total_triggered"] == 4
    assert stats_eval["confirmed_count"] == 2
    assert stats_eval["dismissed_count"] == 1
    assert stats_eval["open_count"] == 1
    assert stats_eval["precision_rate"] == 0.6667

    # 8. Verify Anomaly Detail Context & Feedback Audit Log
    anom_detail = client.get(f"/api/v1/anomalies/{anomaly_ids[0]}").json()
    assert anom_detail["status"] == "CONFIRMED"
    assert len(anom_detail["feedback"]) >= 1
    fb = anom_detail["feedback"][0]
    assert fb["decision"] == "CONFIRMED"
    assert fb["reviewer"] == "sarah_analyst"

    # 9. Verify Invariant: Attempting to re-triage returns 409 Conflict
    repeat_resp = client.patch(
        f"/api/v1/anomalies/{anomaly_ids[0]}/triage",
        json={"decision": "DISMISSED", "reviewer": "another_user"},
    )
    assert repeat_resp.status_code == 409
    assert repeat_resp.headers.get("content-type") == "application/problem+json"
    assert repeat_resp.json()["code"] == "ANOMALY_ALREADY_TRIAGED"

    # 10. Verify Triage Queue Status Filtering
    open_queue = client.get("/api/v1/anomalies?status=OPEN").json()
    open_ids = [item["id"] for item in open_queue["items"]]
    assert anomaly_ids[3] in open_ids
    assert anomaly_ids[0] not in open_ids

    confirmed_queue = client.get("/api/v1/anomalies?status=CONFIRMED").json()
    confirmed_ids = [item["id"] for item in confirmed_queue["items"]]
    assert anomaly_ids[0] in confirmed_ids
    assert anomaly_ids[1] in confirmed_ids

    dismissed_queue = client.get("/api/v1/anomalies?status=DISMISSED").json()
    dismissed_ids = [item["id"] for item in dismissed_queue["items"]]
    assert anomaly_ids[2] in dismissed_ids

    # 11. Verify POST alias to /triage with status alias works on OPEN anomaly
    post_triage_resp = client.post(
        f"/api/v1/anomalies/{anomaly_ids[3]}/triage",
        json={"status": "DISMISSED", "reviewer": "post_tester", "notes": "Tested via POST"},
    )
    assert post_triage_resp.status_code == 200
    assert post_triage_resp.json()["status"] == "DISMISSED"

    # 12. Verify detail response carries amount, currency, and rule_name
    detail_resp = client.get(f"/api/v1/anomalies/{anomaly_ids[3]}").json()
    assert detail_resp["amount"] is not None
    assert detail_resp["currency"] == "USD"
    assert detail_resp["rule_name"] == "Triage Flow Spend Rule"

