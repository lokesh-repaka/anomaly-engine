from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, status
from sqlalchemy.orm import Session

from src.api.deps import get_current_tenant, get_db
from src.core.auth import AuthenticatedUser, require_roles
from src.core.constants import UserRole
from src.models.job import JobType
from src.schemas.job import JobResponse
from src.schemas.reevaluation import (
    BatchReevaluationRequest,
    BatchReevaluationResponse,
)
from src.services.job_service import JobService
from src.services.reevaluation_service import ReevaluationService

router = APIRouter(prefix="/detection", tags=["Detection & Re-Evaluation"])


@router.post(
    "/re-evaluate",
    response_model=BatchReevaluationResponse,
    status_code=status.HTTP_200_OK,
    summary="Batch re-evaluation of historical transactions (FR-802)",
    description=(
        "Re-runs active detection rules and contract agreements against a historical window "
        "of previously ingested transactions without re-ingesting them. Performs strict "
        "anomaly deduplication to prevent duplicate alerts for previously flagged violations."
    ),
)
def reevaluate_historical_batch(
    payload: BatchReevaluationRequest,
    db: Annotated[Session, Depends(get_db)],
    tenant_id: Annotated[str, Depends(get_current_tenant)],
    _user: Annotated[
        AuthenticatedUser,
        Depends(require_roles(UserRole.ADMIN, UserRole.COMPLIANCE_OFFICER)),
    ],
) -> BatchReevaluationResponse:
    """Executes retroactive batch detection against historical transactions scoped to tenant."""
    service = ReevaluationService()
    return service.reevaluate_batch(session=db, request=payload, tenant_id=tenant_id)


@router.post(
    "/re-evaluate/async",
    response_model=JobResponse,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Asynchronous batch re-evaluation",
    description="Registers an asynchronous re-evaluation job and executes in background.",
)
def reevaluate_historical_batch_async(
    payload: BatchReevaluationRequest,
    db: Annotated[Session, Depends(get_db)],
    tenant_id: Annotated[str, Depends(get_current_tenant)],
    background_tasks: BackgroundTasks,
    _user: Annotated[
        AuthenticatedUser,
        Depends(require_roles(UserRole.ADMIN, UserRole.COMPLIANCE_OFFICER)),
    ],
) -> JobResponse:
    """Registers an async job for historical batch re-evaluation."""
    job = JobService.create_job(
        session=db,
        job_type=JobType.HISTORICAL_REEVALUATION,
        tenant_id=tenant_id,
    )
    background_tasks.add_task(
        JobService.run_async_reevaluation,
        job.id,
        tenant_id,
        payload.model_dump(mode="json"),
    )
    return JobResponse.model_validate(job)
