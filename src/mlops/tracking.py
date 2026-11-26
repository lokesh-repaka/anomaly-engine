from __future__ import annotations

from contextlib import contextmanager
from pathlib import Path
from typing import Any, Generator

from src.config import get_settings
from src.core.logging import get_logger

logger = get_logger(__name__)

try:
    import mlflow
    import mlflow.pytorch
    import mlflow.sklearn
    MLFLOW_AVAILABLE = True
except ImportError:
    MLFLOW_AVAILABLE = False


@contextmanager
def mlflow_run(
    experiment_name: str,
    run_name: str,
    tags: dict[str, Any] | None = None,
) -> Generator[Any | None, None, None]:
    """Context manager wrapping any training or evaluation run with MLflow tracking.
    
    Gracefully handles connection failures, falling back to local tracking directory
    or logging silently so training pipelines are never interrupted.
    """
    settings = get_settings()

    if not settings.MLFLOW_ENABLED or not MLFLOW_AVAILABLE:
        yield None
        return

    active_run = None
    try:
        # Determine tracking URI: use configured URI or local fallback directory
        tracking_uri = settings.MLFLOW_TRACKING_URI or "file:./artifacts/mlruns"
        mlflow.set_tracking_uri(tracking_uri)

        # Set or create experiment
        mlflow.set_experiment(experiment_name)

        run_tags = tags or {}
        run_tags["framework"] = "ANOMOLY"
        run_tags["env"] = settings.APP_ENV

        active_run = mlflow.start_run(run_name=run_name, tags=run_tags)
        yield active_run
    except Exception as e:
        logger.warning(
            "mlflow_tracking_error",
            experiment=experiment_name,
            run_name=run_name,
            error=str(e),
        )
        yield None
    finally:
        if active_run and MLFLOW_AVAILABLE:
            try:
                mlflow.end_run()
            except Exception:
                pass


def log_mlflow_params(params: dict[str, Any]) -> None:
    """Safely log parameters to the active MLflow run."""
    if not MLFLOW_AVAILABLE:
        return
    try:
        clean_params = {
            str(k): (str(v) if not isinstance(v, (int, float, bool, str)) else v)
            for k, v in params.items()
            if v is not None
        }
        mlflow.log_params(clean_params)
    except Exception as e:
        logger.debug("mlflow_log_params_failed", error=str(e))


def log_mlflow_metrics(metrics: dict[str, float | int], step: int | None = None) -> None:
    """Safely log metrics to the active MLflow run."""
    if not MLFLOW_AVAILABLE:
        return
    try:
        clean_metrics = {
            str(k): float(v)
            for k, v in metrics.items()
            if isinstance(v, (int, float)) and not isinstance(v, bool)
        }
        mlflow.log_metrics(clean_metrics, step=step)
    except Exception as e:
        logger.debug("mlflow_log_metrics_failed", error=str(e))


def log_mlflow_artifact(local_path: str | Path, artifact_path: str | None = None) -> None:
    """Safely log an artifact file or directory to the active MLflow run."""
    if not MLFLOW_AVAILABLE:
        return
    try:
        p = Path(local_path)
        if p.exists():
            if p.is_dir():
                mlflow.log_artifacts(str(p), artifact_path=artifact_path)
            else:
                mlflow.log_artifact(str(p), artifact_path=artifact_path)
    except Exception as e:
        logger.debug("mlflow_log_artifact_failed", path=str(local_path), error=str(e))


def log_mlflow_model(
    model: Any,
    artifact_path: str,
    registered_model_name: str | None = None,
    flavor: str = "sklearn",
) -> None:
    """Safely log and optionally register a model to MLflow model registry."""
    if not MLFLOW_AVAILABLE:
        return
    try:
        if flavor == "pytorch":
            mlflow.pytorch.log_model(
                model,
                artifact_path=artifact_path,
                registered_model_name=registered_model_name,
            )
        else:
            mlflow.sklearn.log_model(
                model,
                artifact_path=artifact_path,
                registered_model_name=registered_model_name,
            )
    except Exception as e:
        logger.debug(
            "mlflow_log_model_failed",
            artifact_path=artifact_path,
            registered_model_name=registered_model_name,
            error=str(e),
        )
