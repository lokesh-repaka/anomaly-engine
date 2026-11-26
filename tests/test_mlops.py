from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from src.main import app
from src.mlops.prometheus_metrics import (
    ANOMALIES_DETECTED,
    JEV_DECISIONS,
    MODEL_ACCURACY_GAUGE,
    PIPELINE_LATENCY,
    PIPELINE_SHORT_CIRCUITS,
    RULE_HITS,
    TIER_CONTRIBUTION,
)
from src.mlops.tracking import (
    log_mlflow_metrics,
    log_mlflow_params,
    mlflow_run,
)
from src.mlops.feature_store import UnifiedFeatureStore
from scripts.evaluate_model_gate import evaluate_gate


@pytest.fixture
def client() -> TestClient:
    return TestClient(app)


def test_prometheus_metrics_endpoint(client: TestClient) -> None:
    """Tests that the Prometheus /metrics endpoint is live and exposes system metrics across all tiers."""
    # Trigger metrics across multiple tiers
    RULE_HITS.labels(rule_type="threshold", rule_id="test-rule-1", severity="HIGH").inc()
    MODEL_ACCURACY_GAUGE.labels(model_name="gbm_xgboost", tier="5").set(0.92)
    JEV_DECISIONS.labels(action="PASS_TO_PIPELINE").inc()
    ANOMALIES_DETECTED.labels(detection_method="CONTRACT", severity="HIGH").inc()
    TIER_CONTRIBUTION.labels(tier="TIER_5_GBM").inc()
    PIPELINE_SHORT_CIRCUITS.inc()

    response = client.get("/metrics")
    assert response.status_code == 200
    content = response.text
    assert "anomoly_rule_hits_total" in content
    assert "anomoly_model_accuracy_live" in content
    assert "anomoly_jev_decisions_total" in content
    assert "anomoly_detections_total" in content
    assert "anomoly_tier_contribution_total" in content


def test_mlflow_run_context_manager() -> None:
    """Tests that mlflow_run operates gracefully in offline/mock environment with zero crashes."""
    with mlflow_run(
        experiment_name="test-experiment",
        run_name="test-run-1",
        tags={"tier": "test"},
    ) as run:
        log_mlflow_params({"param_a": 10, "param_b": "test_val"})
        log_mlflow_metrics({"metric_acc": 0.88, "metric_loss": 0.12})
    # Must exit context cleanly without raising exception


def test_mlops_api_endpoints(client: TestClient) -> None:
    """Tests the MLOps router endpoints (models, drift, auto-retrain)."""
    # 1. Registered models endpoint
    res_models = client.get("/api/v1/mlops/models")
    assert res_models.status_code == 200
    assert isinstance(res_models.json(), list)

    # 2. Model promotion endpoint
    res_promote = client.post(
        "/api/v1/mlops/promote",
        json={
            "model_name": "anomoly-gbm",
            "version": 1,
            "stage": "Production",
            "archive_existing": True,
        },
    )
    assert res_promote.status_code == 200
    assert res_promote.json()["stage"] == "Production"

    # 3. Drift status endpoint
    res_drift = client.get("/api/v1/mlops/drift-status")
    assert res_drift.status_code == 200
    data = res_drift.json()
    assert "drift_detected" in data

    # 4. Auto retrain check endpoint
    res_retrain = client.post("/api/v1/mlops/auto-retrain-check")
    assert res_retrain.status_code == 200
    retrain_data = res_retrain.json()
    assert "should_retrain" in retrain_data
    assert "reasons" in retrain_data


def test_feature_store_catalog_and_service(client: TestClient) -> None:
    """Tests Feast-compatible Feature Store schema catalog and online feature endpoints."""
    # 1. Feature store catalog via API
    res_catalog = client.get("/api/v1/mlops/features/catalog")
    assert res_catalog.status_code == 200
    catalog = res_catalog.json()
    assert catalog["view_name"] == "transaction_behavioral_features"
    assert catalog["feature_count"] == 10
    feature_names = [f["name"] for f in catalog["features"]]
    assert "account_avg_amount_30d" in feature_names
    assert "amount_to_avg_ratio" in feature_names
    assert "time_since_last_txn_hours" in feature_names

    # 2. Online feature retrieval via API
    res_feat = client.get("/api/v1/mlops/features/account/ACC-TEST-99")
    assert res_feat.status_code == 200
    feat_data = res_feat.json()
    assert feat_data["account_id"] == "ACC-TEST-99"

    # 3. UnifiedFeatureStore python direct contract
    catalog_direct = UnifiedFeatureStore.get_feature_catalog()
    assert catalog_direct["entity"] == "account_id"


def test_evaluate_model_gate_script() -> None:
    """Tests that evaluate_model_gate passes and correctly returns boolean evaluation status."""
    result = evaluate_gate()
    assert isinstance(result, bool)
