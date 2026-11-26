from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from src.api.ai_config import router as ai_config_router
from src.api.anomalies import router as anomalies_router
from src.api.auth import router as auth_router
from src.api.contracts import router as contracts_router
from src.api.detection import router as detection_router
from src.api.health import router as health_router
from src.api.jobs import router as jobs_router
from src.api.ml import router as ml_router
from src.api.ml_gbm import router as ml_gbm_router
from src.api.ml_graph import router as ml_graph_router
from src.api.ml_tcn import router as ml_tcn_router
from src.api.ml_vae import router as ml_vae_router
from src.api.mlops import router as mlops_router
from src.api.reports import router as reports_router
from src.api.rules import router as rules_router
from src.api.transactions import router as transactions_router
from src.api.webhooks import router as webhooks_router
from src.config import get_settings
from src.core.errors import register_error_handlers
from src.core.logging import get_logger, setup_logging
from src.core.middleware import register_middleware
from src.mlops.scheduler import setup_mlops_scheduler

logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """Application lifespan manager for startup and shutdown hooks."""
    settings = get_settings()
    setup_logging()
    logger.info(
        "application_starting",
        app_name=settings.APP_NAME,
        version=settings.APP_VERSION,
        environment=settings.APP_ENV,
    )
    # Pre-warm ML detectors if enabled to avoid cold-start penalty on first request
    if settings.ML_DETECTION_ENABLED:
        from src.ml.detector import IsolationForestDetector
        from src.ml.gbm_detector import GBMDetector
        from src.ml.graph_detector import GraphDetector
        from src.ml.supervised import SupervisedFeedbackDetector
        from src.ml.tcn_detector import TCNDetector
        from src.ml.vae_detector import VAEDetector

        IsolationForestDetector.get_instance()
        SupervisedFeedbackDetector.get_instance()
        GBMDetector.get_instance()
        VAEDetector.get_instance()
        GraphDetector.get_instance()
        TCNDetector.get_instance()

    # Start MLOps background scheduler
    setup_mlops_scheduler(app)

    yield
    logger.info("application_shutting_down")


def create_app() -> FastAPI:
    """FastAPI application factory."""
    settings = get_settings()

    app = FastAPI(
        title=settings.APP_NAME,
        version=settings.APP_VERSION,
        docs_url="/docs" if settings.DEBUG else None,
        redoc_url="/redoc" if settings.DEBUG else None,
        openapi_url="/openapi.json" if settings.DEBUG else None,
        lifespan=lifespan,
    )

    # Register error handlers and middlewares
    register_middleware(app)
    register_error_handlers(app)

    # Prometheus Metrics ASGI App (MLOps Phase 2)
    if getattr(settings, "PROMETHEUS_METRICS_ENABLED", True):
        try:
            from prometheus_client import make_asgi_app
            metrics_app = make_asgi_app()
            app.mount("/metrics", metrics_app)
        except Exception as e:
            logger.warning("prometheus_metrics_mount_failed", error=str(e))

    # Mount routes
    app.include_router(health_router)
    app.include_router(ai_config_router, prefix="/api/v1")
    app.include_router(auth_router, prefix="/api/v1")
    app.include_router(transactions_router, prefix="/api/v1")
    app.include_router(rules_router, prefix="/api/v1")
    app.include_router(anomalies_router, prefix="/api/v1")
    app.include_router(contracts_router, prefix="/api/v1")
    app.include_router(detection_router, prefix="/api/v1")
    app.include_router(jobs_router, prefix="/api/v1")
    app.include_router(ml_router, prefix="/api/v1")
    app.include_router(ml_gbm_router, prefix="/api/v1")
    app.include_router(ml_vae_router, prefix="/api/v1")
    app.include_router(ml_graph_router, prefix="/api/v1")
    app.include_router(ml_tcn_router, prefix="/api/v1")
    app.include_router(mlops_router, prefix="/api/v1")
    app.include_router(reports_router, prefix="/api/v1")
    app.include_router(webhooks_router, prefix="/api/v1")

    return app


app = create_app()

if __name__ == "__main__":
    import uvicorn

    settings = get_settings()
    uvicorn.run("src.main:app", host="0.0.0.0", port=settings.PORT, reload=settings.DEBUG)
