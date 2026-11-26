from __future__ import annotations

import uuid
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Query, status
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from src.api.deps import get_current_tenant, get_db
from src.core.auth import AuthenticatedUser, require_roles
from src.core.constants import UserRole
from src.core.errors import NotFoundError
from src.schemas.anomaly import (
    AnomalyDetailResponse,
    AnomalyFeedbackResponse,
    AnomalyListItem,
    AnomalyTriageRequest,
    AnomalyTriageResponse,
)
from src.schemas.common import PaginatedResponse, PaginationMeta
from src.schemas.explanation import ExplanationRequest, ExplanationResponse
from src.services.anomaly_service import AnomalyService
from src.services.explanation_service import ExplanationService
from src.services.export_service import ExportService

router = APIRouter(prefix="/anomalies", tags=["Anomalies"])


@router.get(
    "",
    response_model=PaginatedResponse[AnomalyListItem],
    status_code=status.HTTP_200_OK,
    summary="List anomalies",
    description="Queries detected anomalies with filtering and pagination for the triage queue.",
)
def list_anomalies(
    db: Annotated[Session, Depends(get_db)],
    tenant_id: Annotated[str, Depends(get_current_tenant)],
    _user: Annotated[
        AuthenticatedUser,
        Depends(require_roles(UserRole.ADMIN, UserRole.COMPLIANCE_OFFICER, UserRole.AUDITOR)),
    ],
    status: Annotated[
        str | None,
        Query(description="Filter by anomaly status (e.g. OPEN, CONFIRMED, DISMISSED)"),
    ] = None,
    severity: Annotated[
        str | None,
        Query(description="Filter by severity (LOW, MEDIUM, HIGH, CRITICAL)"),
    ] = None,
    detection_method: Annotated[
        str | None,
        Query(description="Filter by detection method (RULE, STATISTICAL, ML, CONTRACT)"),
    ] = None,
    rule_id: Annotated[uuid.UUID | None, Query(description="Filter by triggering rule ID")] = None,
    account_id: Annotated[str | None, Query(description="Filter by account ID")] = None,
    start_date: Annotated[
        datetime | None, Query(description="Inclusive lower bound on detected_at")
    ] = None,
    end_date: Annotated[
        datetime | None, Query(description="Inclusive upper bound on detected_at")
    ] = None,
    page: Annotated[int, Query(ge=1, description="Page number (1-indexed)")] = 1,
    page_size: Annotated[int, Query(ge=1, le=100, description="Items per page")] = 20,
) -> PaginatedResponse[AnomalyListItem]:
    """Retrieves paginated anomalies matching filter criteria."""
    items_data, total = AnomalyService.list_anomalies(
        session=db,
        tenant_id=tenant_id,
        status=status,
        severity=severity,
        detection_method=detection_method,
        rule_id=rule_id,
        account_id=account_id,
        start_date=start_date,
        end_date=end_date,
        page=page,
        page_size=page_size,
    )

    items = [AnomalyListItem.model_validate(item) for item in items_data]
    pagination = PaginationMeta(
        total=total,
        page=page,
        page_size=page_size,
        has_next=(page * page_size) < total,
    )

    return PaginatedResponse[AnomalyListItem](items=items, pagination=pagination)


@router.get(
    "/export",
    status_code=status.HTTP_200_OK,
    summary="Export anomalies audit trail",
    description="Streams a memory-efficient CSV export of anomalous transactions.",
)
def export_anomalies(
    db: Annotated[Session, Depends(get_db)],
    tenant_id: Annotated[str, Depends(get_current_tenant)],
    _user: Annotated[
        AuthenticatedUser,
        Depends(require_roles(UserRole.ADMIN, UserRole.COMPLIANCE_OFFICER, UserRole.AUDITOR)),
    ],
    status: Annotated[str | None, Query(description="Filter by anomaly status")] = None,
    severity: Annotated[str | None, Query(description="Filter by severity")] = None,
    rule_id: Annotated[str | None, Query(description="Filter by rule ID")] = None,
    account_id: Annotated[str | None, Query(description="Filter by account ID")] = None,
    start_date: Annotated[datetime | None, Query(description="Filter by created_at start")] = None,
    end_date: Annotated[datetime | None, Query(description="Filter by created_at end")] = None,
    format: Annotated[str, Query(description="Export format (csv)")] = "csv",
) -> StreamingResponse:
    """Streams a CSV export of anomalies filtered by status, severity, date, or tenant."""
    generator = ExportService.stream_anomalies_csv(
        session=db,
        tenant_id=tenant_id,
        status=status,
        severity=severity,
        rule_id=rule_id,
        account_id=account_id,
        start_date=start_date,
        end_date=end_date,
    )
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    filename = f"anomalies_export_{tenant_id}_{timestamp}.csv"
    return StreamingResponse(
        generator,
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get(
    "/{id}",
    response_model=AnomalyDetailResponse,
    status_code=status.HTTP_200_OK,
    summary="Get anomaly details",
    description="Retrieves anomaly context including transaction, rule, and triage history.",
)
def get_anomaly(
    id: uuid.UUID,
    db: Annotated[Session, Depends(get_db)],
    tenant_id: Annotated[str, Depends(get_current_tenant)],
    _user: Annotated[
        AuthenticatedUser,
        Depends(require_roles(UserRole.ADMIN, UserRole.COMPLIANCE_OFFICER, UserRole.AUDITOR)),
    ],
) -> AnomalyDetailResponse:
    """Retrieves a single anomaly with full relational context."""
    anomaly = AnomalyService.get_anomaly(session=db, anomaly_id=id, tenant_id=tenant_id)
    return AnomalyDetailResponse.model_validate(anomaly)


@router.patch(
    "/{id}/triage",
    response_model=AnomalyTriageResponse,
    status_code=status.HTTP_200_OK,
    summary="Triage anomaly",
    description="Submits reviewer judgment and feedback for an OPEN anomaly.",
)
@router.post(
    "/{id}/triage",
    response_model=AnomalyTriageResponse,
    status_code=status.HTTP_200_OK,
    summary="Triage anomaly (POST alias)",
    description="Submits reviewer judgment and feedback for an OPEN anomaly.",
)
def triage_anomaly(
    id: uuid.UUID,
    payload: AnomalyTriageRequest,
    db: Annotated[Session, Depends(get_db)],
    tenant_id: Annotated[str, Depends(get_current_tenant)],
    _user: Annotated[
        AuthenticatedUser,
        Depends(require_roles(UserRole.ADMIN, UserRole.COMPLIANCE_OFFICER)),
    ],
) -> AnomalyTriageResponse:
    """Applies reviewer feedback and transitions an anomaly from OPEN to CONFIRMED or DISMISSED."""
    anomaly, feedback = AnomalyService.triage_anomaly(
        session=db,
        anomaly_id=id,
        payload=payload,
        tenant_id=tenant_id,
    )
    return AnomalyTriageResponse(
        id=anomaly.id,
        status=anomaly.status,
        updated_at=anomaly.updated_at,
        feedback=AnomalyFeedbackResponse.model_validate(feedback),
    )


@router.post(
    "/{id}/explain",
    response_model=ExplanationResponse,
    status_code=status.HTTP_200_OK,
    summary="Generate anomaly explanation",
    description="Generates or retrieves a cached plain-language explanation using LLM.",
)
async def explain_anomaly(
    id: uuid.UUID,
    payload: ExplanationRequest,
    db: Annotated[Session, Depends(get_db)],
    tenant_id: Annotated[str, Depends(get_current_tenant)],
    _user: Annotated[
        AuthenticatedUser,
        Depends(require_roles(UserRole.ADMIN, UserRole.COMPLIANCE_OFFICER)),
    ],
) -> ExplanationResponse:
    """Generates a plain-English explanation for an anomaly, checking two-tier cache first."""
    exp, cached = await ExplanationService.get_or_generate_explanation(
        session=db,
        anomaly_id=id,
        force_regenerate=payload.force_regenerate,
        tenant_id=tenant_id,
    )
    resp = ExplanationResponse.model_validate(exp)
    resp.cached = cached
    return resp


@router.get(
    "/{id}/explanation",
    response_model=ExplanationResponse,
    status_code=status.HTTP_200_OK,
    summary="Get anomaly explanation",
    description="Retrieves the generated explanation for an anomaly if available.",
)
def get_anomaly_explanation(
    id: uuid.UUID,
    db: Annotated[Session, Depends(get_db)],
    tenant_id: Annotated[str, Depends(get_current_tenant)],
    _user: Annotated[
        AuthenticatedUser,
        Depends(require_roles(UserRole.ADMIN, UserRole.COMPLIANCE_OFFICER, UserRole.AUDITOR)),
    ],
) -> ExplanationResponse:
    """Retrieves the stored explanation for an anomaly, returning 404 if not yet generated."""
    anomaly = AnomalyService.get_anomaly(session=db, anomaly_id=id, tenant_id=tenant_id)
    if anomaly.explanation is None:
        raise NotFoundError(
            f"No explanation found for anomaly with ID '{id}'",
            code="EXPLANATION_NOT_FOUND",
        )
    resp = ExplanationResponse.model_validate(anomaly.explanation)
    resp.cached = True
    return resp
