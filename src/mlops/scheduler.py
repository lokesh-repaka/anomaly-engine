from __future__ import annotations

from typing import Any
from apscheduler.schedulers.asyncio import AsyncIOScheduler

from src.core.logging import get_logger
from src.database import get_db_session

logger = get_logger(__name__)

_scheduler: AsyncIOScheduler | None = None


def get_scheduler() -> AsyncIOScheduler:
    """Returns singleton AsyncIOScheduler instance."""
    global _scheduler
    if _scheduler is None:
        _scheduler = AsyncIOScheduler()
    return _scheduler


async def scheduled_retraining_job() -> None:
    """Scheduled task to check auto-retraining triggers across feedback and data drift."""
    from src.mlops.retraining_trigger import check_and_trigger_retraining

    logger.info("scheduled_retraining_job_started")
    try:
        with get_db_session() as session:
            result = check_and_trigger_retraining(session)
            logger.info("scheduled_retraining_job_completed", result=result)
    except Exception as e:
        logger.error("scheduled_retraining_job_failed", error=str(e))


def setup_mlops_scheduler(app: Any) -> AsyncIOScheduler:
    """Configures and starts background cron schedules on FastAPI application startup."""
    scheduler = get_scheduler()

    if not scheduler.running:
        # Schedule daily retraining check at 02:00 UTC (or interval for active operations)
        scheduler.add_job(
            scheduled_retraining_job,
            "interval",
            hours=24,
            id="mlops_retraining_check",
            replace_existing=True,
        )
        try:
            scheduler.start()
            logger.info("mlops_background_scheduler_started")
        except Exception as e:
            logger.warning("mlops_scheduler_start_warning", error=str(e))

    return scheduler
