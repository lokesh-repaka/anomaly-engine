from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy.orm import Session

from src.core.constants import DEFAULT_TENANT_ID
from src.core.errors import NotFoundError
from src.core.logging import get_logger
from src.database import SessionLocal
from src.models.job import Job, JobStatus, JobType
from src.schemas.reevaluation import BatchReevaluationRequest
from src.services.reevaluation_service import ReevaluationService
from src.services.transaction_service import TransactionService

logger = get_logger(__name__)


class JobService:
    """Service managing asynchronous task lifecycle, state transitions, and background execution."""

    @staticmethod
    def create_job(
        session: Session,
        job_type: JobType | str,
        tenant_id: str = DEFAULT_TENANT_ID,
    ) -> Job:
        """Registers a new pending asynchronous job."""
        job_type_str = job_type.value if isinstance(job_type, JobType) else job_type
        job = Job(
            id=uuid.uuid4(),
            tenant_id=tenant_id,
            job_type=job_type_str,
            status=JobStatus.PENDING.value,
            progress_pct=0,
            result_summary={},
        )
        session.add(job)
        session.commit()
        session.refresh(job)
        logger.info(
            "async_job_created",
            job_id=str(job.id),
            job_type=job_type_str,
            tenant_id=tenant_id,
        )
        return job

    @staticmethod
    def get_job(
        session: Session,
        job_id: uuid.UUID,
        tenant_id: str = DEFAULT_TENANT_ID,
    ) -> Job:
        """Retrieves an asynchronous job by ID enforcing tenant boundary."""
        job = session.get(Job, job_id)
        if job is None or job.tenant_id != tenant_id:
            raise NotFoundError(f"Job '{job_id}' not found")
        return job

    @staticmethod
    def list_jobs(
        session: Session,
        tenant_id: str = DEFAULT_TENANT_ID,
        limit: int = 50,
    ) -> list[Job]:
        """Lists recent asynchronous jobs for a tenant."""
        from sqlalchemy import desc, select
        stmt = (
            select(Job)
            .where(Job.tenant_id == tenant_id)
            .order_by(desc(Job.created_at))
            .limit(limit)
        )
        return list(session.execute(stmt).scalars().all())

    @classmethod
    def run_async_csv_upload(
        cls,
        job_id: uuid.UUID,
        tenant_id: str,
        content: str,
    ) -> None:
        """Executes CSV parsing, validation, and detection rules in a background worker context."""
        with SessionLocal() as db:
            job = db.get(Job, job_id)
            if not job:
                return

            try:
                job.status = JobStatus.PROCESSING.value
                job.progress_pct = 20
                db.commit()

                # Process transaction upload
                result = TransactionService.process_csv_upload(
                    session=db,
                    content=content,
                    tenant_id=tenant_id,
                )

                job.status = JobStatus.COMPLETED.value
                job.progress_pct = 100
                job.completed_at = datetime.now(UTC)
                job.result_summary = {
                    "total_rows_processed": result.total_rows_processed,
                    "successful_inserts": result.successful_inserts,
                    "skipped_duplicates": result.skipped_duplicates,
                    "failed_rows": result.failed_rows,
                    "anomalies_detected": result.anomalies_detected,
                    "processing_time_ms": result.processing_time_ms,
                    "errors_count": len(result.errors),
                }
                db.commit()
                logger.info(
                    "async_csv_upload_completed",
                    job_id=str(job_id),
                    successful_inserts=result.successful_inserts,
                )
            except Exception as exc:
                db.rollback()
                job.status = JobStatus.FAILED.value
                job.error_message = str(exc)
                job.completed_at = datetime.now(UTC)
                db.commit()
                logger.error("async_csv_upload_failed", job_id=str(job_id), error=str(exc))

    @classmethod
    def run_async_reevaluation(
        cls,
        job_id: uuid.UUID,
        tenant_id: str,
        request_dict: dict[str, Any],
    ) -> None:
        """Executes historical retroactive re-evaluation in a background worker context."""
        with SessionLocal() as db:
            job = db.get(Job, job_id)
            if not job:
                return

            try:
                job.status = JobStatus.PROCESSING.value
                job.progress_pct = 20
                db.commit()

                req = BatchReevaluationRequest.model_validate(request_dict)
                reeval_service = ReevaluationService()
                response = reeval_service.reevaluate_batch(
                    session=db,
                    request=req,
                    tenant_id=tenant_id,
                )

                job.status = JobStatus.COMPLETED.value
                job.progress_pct = 100
                job.completed_at = datetime.now(UTC)
                job.result_summary = response.model_dump(mode="json")
                db.commit()
                logger.info(
                    "async_reevaluation_completed",
                    job_id=str(job_id),
                    scanned=response.transactions_scanned,
                    anomalies=response.anomalies_flagged,
                )
            except Exception as exc:
                db.rollback()
                job.status = JobStatus.FAILED.value
                job.error_message = str(exc)
                job.completed_at = datetime.now(UTC)
                db.commit()
                logger.error("async_reevaluation_failed", job_id=str(job_id), error=str(exc))
