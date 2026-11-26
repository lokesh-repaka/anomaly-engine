"""API transport layer routers."""

from src.api.ai_config import router as ai_config_router
from src.api.anomalies import router as anomalies_router
from src.api.auth import router as auth_router
from src.api.contracts import router as contracts_router
from src.api.detection import router as detection_router
from src.api.health import router as health_router
from src.api.jobs import router as jobs_router
from src.api.ml import router as ml_router
from src.api.reports import router as reports_router
from src.api.rules import router as rules_router
from src.api.transactions import router as transactions_router
from src.api.webhooks import router as webhooks_router

__all__ = [
    "ai_config_router",
    "anomalies_router",
    "auth_router",
    "contracts_router",
    "detection_router",
    "health_router",
    "jobs_router",
    "ml_router",
    "reports_router",
    "rules_router",
    "transactions_router",
    "webhooks_router",
]
