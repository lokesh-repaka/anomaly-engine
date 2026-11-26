from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from src.api.deps import get_current_tenant, get_db
from src.core.auth import AuthenticatedUser, require_roles
from src.core.constants import UserRole
from src.schemas.job import JobResponse
from src.services.job_service import JobService

router = APIRouter(prefix="/jobs", tags=["Asynchronous Task Queue"])


@router.get(
    "",
    response_model=list[JobResponse],
    status_code=status.HTTP_200_OK,
    summary="List asynchronous jobs",
    description="Retrieves a list of asynchronous background jobs scoped to the caller's tenant.",
)
def list_jobs(
    db: Annotated[Session, Depends(get_db)],
    tenant_id: Annotated[str, Depends(get_current_tenant)],
    _user: Annotated[
        AuthenticatedUser,
        Depends(
            require_roles(
                UserRole.ADMIN,
                UserRole.COMPLIANCE_OFFICER,
                UserRole.AUDITOR,
                UserRole.INGESTION_SERVICE,
            )
        ),
    ],
    limit: int = 50,
) -> list[JobResponse]:
    """Retrieves all asynchronous jobs for the current tenant."""
    jobs = JobService.list_jobs(session=db, tenant_id=tenant_id, limit=limit)
    return [JobResponse.model_validate(j) for j in jobs]


@router.get(
    "/{id}",
    response_model=JobResponse,
    status_code=status.HTTP_200_OK,
    summary="Get async job status",
    description=(
        "Polls execution status, completion percentage, "
        "and output metrics for an asynchronous task."
    ),
)
def get_job_status(
    id: uuid.UUID,
    db: Annotated[Session, Depends(get_db)],
    tenant_id: Annotated[str, Depends(get_current_tenant)],
    _user: Annotated[
        AuthenticatedUser,
        Depends(
            require_roles(
                UserRole.ADMIN,
                UserRole.COMPLIANCE_OFFICER,
                UserRole.AUDITOR,
                UserRole.INGESTION_SERVICE,
            )
        ),
    ],
) -> JobResponse:
    """Retrieves asynchronous job details scoped to caller's tenant."""
    job = JobService.get_job(session=db, job_id=id, tenant_id=tenant_id)
    return JobResponse.model_validate(job)
