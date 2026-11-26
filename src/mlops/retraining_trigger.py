from __future__ import annotations

import json
from pathlib import Path
from sqlalchemy import select
from sqlalchemy.orm import Session

from src.config import get_settings
from src.core.logging import get_logger
from src.mlops.alerting import send_slack_alert
from src.mlops.prometheus_metrics import MODEL_TRAINING_COUNTER
from src.models.feedback import AnomalyFeedback

logger = get_logger(__name__)


def read_latest_drift_result(report_path: str = "artifacts/rule_drift_report.json") -> bool:
    """Reads latest saved Evidently drift summary JSON. Returns True if drift detected."""
    p = Path(report_path)
    if not p.exists():
        return False
    try:
        with open(p, "r") as f:
            data = json.load(f)
            return bool(data.get("dataset_drift", False))
    except Exception as e:
        logger.warning("read_drift_result_failed", error=str(e))
        return False


def check_and_trigger_retraining(session: Session) -> dict[str, Any]:
    """Evaluates feedback accumulation and drift signals to determine if auto-retraining is needed."""
    settings = get_settings()

    # 1. Check feedback accumulation
    stmt = select(AnomalyFeedback)
    all_feedback = session.scalars(stmt).all()
    feedback_count = len(all_feedback)

    # 2. Check drift flag
    drift_detected = read_latest_drift_result()

    reasons: list[str] = []
    if feedback_count >= settings.RETRAIN_FEEDBACK_THRESHOLD:
        reasons.append(f"feedback_threshold_reached ({feedback_count} samples)")
    if drift_detected:
        reasons.append("data_drift_detected")

    results: dict[str, Any] = {
        "should_retrain": bool(reasons),
        "reasons": reasons,
        "feedback_count": feedback_count,
        "drift_detected": drift_detected,
        "models_retrained": [],
    }

    if not reasons:
        logger.debug("auto_retraining_check_passed_no_trigger", feedback_count=feedback_count)
        return results

    logger.info("auto_retraining_triggered", reasons=reasons)
    trigger_reason_str = ";".join(reasons)

    # Trigger ML models retraining
    from src.services.feedback_ml_service import FeedbackMLService
    from src.services.gbm_service import GBMService
    from src.services.vae_service import VAEService
    from src.services.graph_service import GraphService
    from src.services.tcn_service import TCNService

    # Tier 4 Feedback model
    try:
        if feedback_count >= 10:
            fb_res = FeedbackMLService.train_feedback_model(session=session)
            results["models_retrained"].append("supervised_feedback")
            MODEL_TRAINING_COUNTER.labels(model_name="supervised_feedback", trigger_reason=trigger_reason_str).inc()
    except Exception as e:
        logger.warning("auto_retrain_feedback_failed", error=str(e))

    # Tier 5 GBM
    try:
        if feedback_count >= 10:
            gbm_res = GBMService.train(session=session)
            results["models_retrained"].append("gbm")
            MODEL_TRAINING_COUNTER.labels(model_name="gbm", trigger_reason=trigger_reason_str).inc()
    except Exception as e:
        logger.warning("auto_retrain_gbm_failed", error=str(e))

    # Tier 6 VAE
    try:
        vae_res = VAEService.train(session=session)
        results["models_retrained"].append("vae")
        MODEL_TRAINING_COUNTER.labels(model_name="vae", trigger_reason=trigger_reason_str).inc()
    except Exception as e:
        logger.warning("auto_retrain_vae_failed", error=str(e))

    # Tier 7 Graph
    try:
        graph_res = GraphService.train(session=session)
        results["models_retrained"].append("graph")
        MODEL_TRAINING_COUNTER.labels(model_name="graph", trigger_reason=trigger_reason_str).inc()
    except Exception as e:
        logger.warning("auto_retrain_graph_failed", error=str(e))

    # Tier 8 TCN
    try:
        tcn_res = TCNService.train(session=session)
        results["models_retrained"].append("tcn")
        MODEL_TRAINING_COUNTER.labels(model_name="tcn", trigger_reason=trigger_reason_str).inc()
    except Exception as e:
        logger.warning("auto_retrain_tcn_failed", error=str(e))

    return results
