from __future__ import annotations

from typing import Any
from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy.orm import Session

from src.database import get_db
from src.mlops.registry import list_registered_models, promote_model_stage
from src.mlops.retraining_trigger import check_and_trigger_retraining, read_latest_drift_result
from src.mlops.drift_report import run_drift_analysis

router = APIRouter(prefix="/mlops", tags=["MLOps & Observability"])


class ModelPromotionRequest(BaseModel):
    model_name: str
    version: int | str
    stage: str = "Production"
    archive_existing: bool = True


@router.get("/models", summary="List registered models and stages in MLflow Registry")
def get_registered_models() -> list[dict[str, Any]]:
    """Returns model versions, stages (Staging/Production), and run lineage."""
    return list_registered_models()


@router.post("/promote", summary="Promote model version in MLflow Model Registry")
def promote_model(request: ModelPromotionRequest) -> dict[str, Any]:
    """Transitions a model version to a target stage (Staging, Production, Archived)."""
    success = promote_model_stage(
        model_name=request.model_name,
        version=request.version,
        stage=request.stage,
        archive_existing_versions=request.archive_existing,
    )
    return {
        "success": success,
        "model_name": request.model_name,
        "version": request.version,
        "stage": request.stage,
    }


@router.post("/drift-check", summary="Trigger Evidently AI data and rule drift analysis")
def trigger_drift_check(
    reference_days: int = Query(default=30, ge=7, le=90),
    current_days: int = Query(default=7, ge=1, le=30),
    session: Session = Depends(get_db),
) -> dict[str, Any]:
    """Compares current transaction features vs baseline and outputs drift metrics."""
    return run_drift_analysis(
        session=session,
        reference_days=reference_days,
        current_days=current_days,
    )


@router.get("/drift-status", summary="Get latest data drift check status")
def get_drift_status() -> dict[str, Any]:
    """Returns current drift flag and metrics from the last evaluated drift analysis."""
    drift_detected = read_latest_drift_result()
    return {
        "drift_detected": drift_detected,
        "report_path": "artifacts/reports/data_drift_report.html",
    }


@router.post("/auto-retrain-check", summary="Evaluate auto-retraining triggers (feedback + drift)")
def evaluate_auto_retraining(session: Session = Depends(get_db)) -> dict[str, Any]:
    """Evaluates feedback label count and data drift signals to conditionally trigger retraining."""
    return check_and_trigger_retraining(session=session)


@router.get("/features/catalog", summary="Get Feast Feature Store catalog and schema metadata")
def get_feature_store_catalog() -> dict[str, Any]:
    """Returns the registered 10-dimensional behavioral feature view schema and entity definitions."""
    from src.mlops.feature_store import UnifiedFeatureStore
    return UnifiedFeatureStore.get_feature_catalog()


@router.get("/features/account/{account_id}", summary="Fetch online features for an account")
def get_account_online_features(account_id: str, session: Session = Depends(get_db)) -> dict[str, Any]:
    """Retrieves online / cached behavioral features for an account entity from the feature store."""
    from src.mlops.feature_store import UnifiedFeatureStore
    features = UnifiedFeatureStore.get_online_features(account_id=account_id, session=session)
    return {
        "account_id": account_id,
        "features": features,
        "source": "online_store" if features else "not_found",
    }
