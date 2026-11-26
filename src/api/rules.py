from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.orm import Session

from src.api.deps import get_current_tenant, get_db
from src.core.auth import AuthenticatedUser, require_roles
from src.core.constants import UserRole
from src.schemas.reevaluation import (
    BatchReevaluationResponse,
    SingleRuleReevaluationRequest,
)
from src.schemas.rule import (
    RuleCreate,
    RuleResponse,
    RuleStatsResponse,
    RuleStatusUpdate,
)
from src.services.reevaluation_service import ReevaluationService
from src.services.rule_service import RuleService

router = APIRouter(prefix="/rules", tags=["Rules"])


@router.post(
    "",
    response_model=RuleResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create detection rule",
    description="Registers a new detection rule and validates parameters per rule type.",
)
def create_rule(
    payload: RuleCreate,
    db: Annotated[Session, Depends(get_db)],
    tenant_id: Annotated[str, Depends(get_current_tenant)],
    _user: Annotated[AuthenticatedUser, Depends(require_roles(UserRole.ADMIN))],
) -> RuleResponse:
    """Creates a new anomaly detection rule."""
    rule = RuleService.create_rule(session=db, payload=payload, tenant_id=tenant_id)
    return RuleResponse.model_validate(rule)


@router.get(
    "",
    response_model=list[RuleResponse],
    status_code=status.HTTP_200_OK,
    summary="List all rules",
    description="Retrieves all registered detection rules ordered by creation date.",
)
def list_rules(
    db: Annotated[Session, Depends(get_db)],
    tenant_id: Annotated[str, Depends(get_current_tenant)],
    _user: Annotated[
        AuthenticatedUser,
        Depends(require_roles(UserRole.ADMIN, UserRole.COMPLIANCE_OFFICER, UserRole.AUDITOR)),
    ],
    rule_type: Annotated[str | None, Query(description="Filter by rule type")] = None,
    is_active: Annotated[bool | None, Query(description="Filter by active status")] = None,
) -> list[RuleResponse]:
    """Retrieves all detection rules with optional filters."""
    rules = RuleService.list_rules(
        session=db,
        tenant_id=tenant_id,
        rule_type=rule_type,
        is_active=is_active,
    )
    return [RuleResponse.model_validate(r) for r in rules]


@router.get(
    "/{id}",
    response_model=RuleResponse,
    status_code=status.HTTP_200_OK,
    summary="Get rule by ID",
    description="Retrieves a single rule definition by UUID.",
)
def get_rule(
    id: uuid.UUID,
    db: Annotated[Session, Depends(get_db)],
    tenant_id: Annotated[str, Depends(get_current_tenant)],
    _user: Annotated[
        AuthenticatedUser,
        Depends(require_roles(UserRole.ADMIN, UserRole.COMPLIANCE_OFFICER, UserRole.AUDITOR)),
    ],
) -> RuleResponse:
    """Retrieves a rule by ID."""
    rule = RuleService.get_rule(session=db, rule_id=id, tenant_id=tenant_id)
    return RuleResponse.model_validate(rule)


@router.patch(
    "/{id}/status",
    response_model=RuleResponse,
    status_code=status.HTTP_200_OK,
    summary="Toggle rule status",
    description="Activates or deactivates an existing detection rule.",
)
def update_rule_status(
    id: uuid.UUID,
    payload: RuleStatusUpdate,
    db: Annotated[Session, Depends(get_db)],
    tenant_id: Annotated[str, Depends(get_current_tenant)],
    _user: Annotated[AuthenticatedUser, Depends(require_roles(UserRole.ADMIN))],
) -> RuleResponse:
    """Updates the active status of a rule."""
    rule = RuleService.set_rule_status(
        session=db, rule_id=id, is_active=payload.is_active, tenant_id=tenant_id
    )
    return RuleResponse.model_validate(rule)


@router.delete(
    "/{id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete rule",
    description="Deletes a detection rule by UUID. Anomaly rule_id is set to NULL on delete.",
)
def delete_rule(
    id: uuid.UUID,
    db: Annotated[Session, Depends(get_db)],
    tenant_id: Annotated[str, Depends(get_current_tenant)],
    _user: Annotated[AuthenticatedUser, Depends(require_roles(UserRole.ADMIN))],
) -> Response:
    """Deletes a rule by ID."""
    RuleService.delete_rule(session=db, rule_id=id, tenant_id=tenant_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get(
    "/{id}/stats",
    response_model=RuleStatsResponse,
    status_code=status.HTTP_200_OK,
    summary="Get rule effectiveness statistics",
    description="Returns precision metrics and triage breakdown for a detection rule.",
)
def get_rule_stats(
    id: uuid.UUID,
    db: Annotated[Session, Depends(get_db)],
    tenant_id: Annotated[str, Depends(get_current_tenant)],
    _user: Annotated[
        AuthenticatedUser,
        Depends(require_roles(UserRole.ADMIN, UserRole.COMPLIANCE_OFFICER, UserRole.AUDITOR)),
    ],
) -> RuleStatsResponse:
    """Calculates rule evaluation effectiveness and precision rate."""
    return RuleService.get_rule_stats(session=db, rule_id=id, tenant_id=tenant_id)


@router.post(
    "/{id}/reevaluate",
    response_model=BatchReevaluationResponse,
    status_code=status.HTTP_200_OK,
    summary="Re-evaluate single rule across historical transactions",
    description="Retroactively runs this specific rule against transactions with deduplication.",
)
def reevaluate_rule(
    id: uuid.UUID,
    payload: SingleRuleReevaluationRequest,
    db: Annotated[Session, Depends(get_db)],
    tenant_id: Annotated[str, Depends(get_current_tenant)],
    _user: Annotated[
        AuthenticatedUser,
        Depends(require_roles(UserRole.ADMIN, UserRole.COMPLIANCE_OFFICER)),
    ],
) -> BatchReevaluationResponse:
    """Executes retroactive batch detection for a single rule."""
    service = ReevaluationService()
    return service.reevaluate_single_rule(
        session=db, rule_id=id, request=payload, tenant_id=tenant_id
    )
