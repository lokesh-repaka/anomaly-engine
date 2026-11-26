from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.orm import Session

from src.api.deps import get_current_tenant, get_db
from src.core.auth import AuthenticatedUser, require_roles
from src.core.constants import UserRole
from src.schemas.common import PaginatedResponse, PaginationMeta
from src.schemas.contract import (
    ContractCreate,
    ContractResponse,
    ContractUpdate,
)
from src.schemas.reevaluation import (
    BatchReevaluationResponse,
    SingleRuleReevaluationRequest,
)
from src.services.contract_service import ContractService
from src.services.reevaluation_service import ReevaluationService

router = APIRouter(prefix="/contracts", tags=["Contracts"])


@router.post(
    "",
    response_model=ContractResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create contract agreement",
    description=(
        "Registers a vendor/account contract with specific clauses (pricing, spending limits)."
    ),
)
def create_contract(
    payload: ContractCreate,
    db: Annotated[Session, Depends(get_db)],
    tenant_id: Annotated[str, Depends(get_current_tenant)],
    _user: Annotated[AuthenticatedUser, Depends(require_roles(UserRole.ADMIN))],
) -> ContractResponse:
    """Creates a new contract with clauses, enforcing non-overlapping active periods."""
    contract = ContractService.create_contract(db=db, contract_in=payload, tenant_id=tenant_id)
    return ContractResponse.model_validate(contract)


@router.get(
    "",
    response_model=PaginatedResponse[ContractResponse],
    status_code=status.HTTP_200_OK,
    summary="List contracts",
    description="Retrieves a paginated list of contracts with optional filters.",
)
def list_contracts(
    db: Annotated[Session, Depends(get_db)],
    tenant_id: Annotated[str, Depends(get_current_tenant)],
    _user: Annotated[
        AuthenticatedUser,
        Depends(require_roles(UserRole.ADMIN, UserRole.COMPLIANCE_OFFICER, UserRole.AUDITOR)),
    ],
    vendor_id: str | None = Query(None, description="Filter by vendor ID"),
    account_id: str | None = Query(None, description="Filter by account ID"),
    is_active: bool | None = Query(None, description="Filter by active status"),
    search: str | None = Query(None, description="Search by vendor, name, or account ID"),
    page: int = Query(1, ge=1, description="Page number"),
    page_size: int = Query(50, ge=1, le=100, description="Items per page"),
) -> PaginatedResponse[ContractResponse]:
    """Lists contracts with filters and pagination."""
    contracts, total = ContractService.list_contracts(
        db=db,
        tenant_id=tenant_id,
        vendor_id=vendor_id,
        account_id=account_id,
        is_active=is_active,
        search=search,
        page=page,
        page_size=page_size,
    )
    items = [ContractResponse.model_validate(c) for c in contracts]
    return PaginatedResponse(
        items=items,
        pagination=PaginationMeta(
            total=total,
            page=page,
            page_size=page_size,
            has_next=(page * page_size) < total,
        ),
    )


@router.get(
    "/{id}",
    response_model=ContractResponse,
    status_code=status.HTTP_200_OK,
    summary="Get contract by ID",
    description="Retrieves full contract definition including all nested clauses.",
)
def get_contract(
    id: uuid.UUID,
    db: Annotated[Session, Depends(get_db)],
    tenant_id: Annotated[str, Depends(get_current_tenant)],
    _user: Annotated[
        AuthenticatedUser,
        Depends(require_roles(UserRole.ADMIN, UserRole.COMPLIANCE_OFFICER, UserRole.AUDITOR)),
    ],
) -> ContractResponse:
    """Retrieves a single contract by UUID."""
    contract = ContractService.get_contract(db=db, contract_id=id, tenant_id=tenant_id)
    return ContractResponse.model_validate(contract)


@router.patch(
    "/{id}",
    response_model=ContractResponse,
    status_code=status.HTTP_200_OK,
    summary="Update contract",
    description="Updates contract active state or name.",
)
def update_contract(
    id: uuid.UUID,
    payload: ContractUpdate,
    db: Annotated[Session, Depends(get_db)],
    tenant_id: Annotated[str, Depends(get_current_tenant)],
    _user: Annotated[AuthenticatedUser, Depends(require_roles(UserRole.ADMIN))],
) -> ContractResponse:
    """Updates contract fields."""
    contract = ContractService.update_contract(
        db=db, contract_id=id, update_in=payload, tenant_id=tenant_id
    )
    return ContractResponse.model_validate(contract)


@router.delete(
    "/{id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete contract",
    description="Deletes a contract and its clauses.",
)
def delete_contract(
    id: uuid.UUID,
    db: Annotated[Session, Depends(get_db)],
    tenant_id: Annotated[str, Depends(get_current_tenant)],
    _user: Annotated[AuthenticatedUser, Depends(require_roles(UserRole.ADMIN))],
) -> Response:
    """Deletes a contract by ID."""
    ContractService.delete_contract(db=db, contract_id=id, tenant_id=tenant_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/{id}/reevaluate",
    response_model=BatchReevaluationResponse,
    status_code=status.HTTP_200_OK,
    summary="Re-evaluate single contract across historical transactions",
    description="Retroactively runs contract against transactions with deduplication.",
)
def reevaluate_contract(
    id: uuid.UUID,
    payload: SingleRuleReevaluationRequest,
    db: Annotated[Session, Depends(get_db)],
    tenant_id: Annotated[str, Depends(get_current_tenant)],
    _user: Annotated[
        AuthenticatedUser,
        Depends(require_roles(UserRole.ADMIN, UserRole.COMPLIANCE_OFFICER)),
    ],
) -> BatchReevaluationResponse:
    """Executes retroactive batch detection for a single contract."""
    service = ReevaluationService()
    return service.reevaluate_single_contract(
        session=db, contract_id=id, request=payload, tenant_id=tenant_id
    )
