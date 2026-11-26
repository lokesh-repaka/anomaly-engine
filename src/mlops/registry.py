from __future__ import annotations

from typing import Any

from src.config import get_settings
from src.core.logging import get_logger

logger = get_logger(__name__)

try:
    import mlflow
    from mlflow.tracking import MlflowClient
    MLFLOW_AVAILABLE = True
except ImportError:
    MLFLOW_AVAILABLE = False


def get_mlflow_client() -> MlflowClient | None:
    """Instantiates and returns an MLflow client connected to configured tracking URI."""
    if not MLFLOW_AVAILABLE:
        return None
    settings = get_settings()
    try:
        tracking_uri = settings.MLFLOW_TRACKING_URI or "file:./artifacts/mlruns"
        return MlflowClient(tracking_uri=tracking_uri)
    except Exception as e:
        logger.warning("mlflow_client_init_failed", error=str(e))
        return None


def get_production_model_uri(model_name: str) -> str:
    """Constructs model URI pointing to Production stage or latest version in registry."""
    return f"models:/{model_name}/Production"


def promote_model_stage(
    model_name: str,
    version: int | str,
    stage: str = "Production",
    archive_existing_versions: bool = True,
) -> bool:
    """Transitions a registered model version to target stage (e.g. Staging, Production)."""
    client = get_mlflow_client()
    if not client:
        logger.warning("mlflow_client_unavailable_for_promotion", model=model_name)
        return False

    try:
        client.transition_model_version_stage(
            name=model_name,
            version=str(version),
            stage=stage,
            archive_existing_versions=archive_existing_versions,
        )
        logger.info(
            "model_promoted_in_registry",
            model=model_name,
            version=version,
            stage=stage,
        )
        return True
    except Exception as e:
        logger.error(
            "model_promotion_failed",
            model=model_name,
            version=version,
            stage=stage,
            error=str(e),
        )
        return False


def list_registered_models() -> list[dict[str, Any]]:
    """Returns summary metadata of all registered models and their stages."""
    client = get_mlflow_client()
    if not client:
        return []

    try:
        models = client.search_registered_models()
        results = []
        for m in models:
            latest_versions = [
                {
                    "version": v.version,
                    "stage": v.current_stage,
                    "status": v.status,
                    "run_id": v.run_id,
                }
                for v in m.latest_versions
            ]
            results.append({
                "name": m.name,
                "latest_versions": latest_versions,
                "description": m.description,
            })
        return results
    except Exception as e:
        logger.warning("list_registered_models_failed", error=str(e))
        return []
