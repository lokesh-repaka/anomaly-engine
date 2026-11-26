from __future__ import annotations

from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Query, status
from fastapi.responses import JSONResponse, Response, StreamingResponse
from sqlalchemy.orm import Session

from src.api.deps import get_current_tenant, get_db
from src.core.auth import AuthenticatedUser, require_roles
from src.core.constants import UserRole
from src.services.export_service import ExportService

router = APIRouter(prefix="/reports", tags=["Compliance Reports & Analytics"])


@router.get(
    "/precision",
    status_code=status.HTTP_200_OK,
    summary="Generate rule precision report",
    description="Calculates system-wide and rule-specific precision metrics from human triage.",
)
def get_precision_report(
    db: Annotated[Session, Depends(get_db)],
    tenant_id: Annotated[str, Depends(get_current_tenant)],
    _user: Annotated[
        AuthenticatedUser,
        Depends(require_roles(UserRole.ADMIN, UserRole.COMPLIANCE_OFFICER, UserRole.AUDITOR)),
    ],
    format: Annotated[str, Query(description="Response format: 'json' or 'csv'")] = "json",
) -> Response:
    """Returns rule-level precision breakdown in JSON or streaming CSV format."""
    report_data = ExportService.generate_precision_report(session=db, tenant_id=tenant_id)

    if format.lower() == "csv":
        generator = ExportService.stream_precision_report_csv(report_data)
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"precision_report_{tenant_id}_{timestamp}.csv"
        return StreamingResponse(
            generator,
            media_type="text/csv",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )

    return JSONResponse(content=report_data)
