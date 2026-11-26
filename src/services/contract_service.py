from __future__ import annotations

import uuid
from typing import TYPE_CHECKING

from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import selectinload

from src.core.constants import DEFAULT_TENANT_ID
from src.core.errors import ConflictError, NotFoundError
from src.core.logging import get_logger
from src.models.contract import Contract, ContractClause
from src.schemas.contract import ContractCreate, ContractUpdate

if TYPE_CHECKING:
    from sqlalchemy.orm import Session

logger = get_logger(__name__)


class ContractService:
    """Service handling CRUD operations and validation for vendor/account contracts."""

    @staticmethod
    def create_contract(
        db: Session, contract_in: ContractCreate, tenant_id: str = DEFAULT_TENANT_ID
    ) -> Contract:
        """Create a new contract and its clauses,
        enforcing non-overlapping active windows per tenant.
        """
        # Check for overlapping active contract for the same vendor and account in this tenant
        if contract_in.is_active:
            account_filter = (
                Contract.account_id == contract_in.account_id
                if contract_in.account_id is not None
                else Contract.account_id.is_(None)
            )
            overlap_stmt = select(Contract).where(
                and_(
                    Contract.tenant_id == tenant_id,
                    Contract.vendor_id == contract_in.vendor_id,
                    account_filter,
                    Contract.is_active.is_(True),
                    Contract.effective_from <= contract_in.effective_to,
                    Contract.effective_to >= contract_in.effective_from,
                )
            )
            existing = db.execute(overlap_stmt).scalars().first()
            if existing is not None:
                raise ConflictError(
                    detail=(
                        f"An active contract '{existing.name}' ({existing.id}) already covers "
                        f"window [{existing.effective_from.isoformat()} to "
                        f"{existing.effective_to.isoformat()}] for vendor "
                        f"'{contract_in.vendor_id}'."
                    ),
                    code="CONTRACT_OVERLAP",
                )

        contract = Contract(
            id=uuid.uuid4(),
            tenant_id=tenant_id,
            name=contract_in.name,
            vendor_id=contract_in.vendor_id,
            account_id=contract_in.account_id,
            effective_from=contract_in.effective_from,
            effective_to=contract_in.effective_to,
            is_active=contract_in.is_active,
        )

        for clause_in in contract_in.clauses:
            clause = ContractClause(
                id=uuid.uuid4(),
                contract_id=contract.id,
                clause_type=str(clause_in.clause_type),
                severity=str(clause_in.severity),
                parameter_name=clause_in.parameter_name,
                parameter_value=clause_in.parameter_value,
            )
            contract.clauses.append(clause)

        db.add(contract)
        db.commit()
        db.refresh(contract)

        logger.info(
            "contract_created",
            contract_id=str(contract.id),
            vendor_id=contract.vendor_id,
            clauses_count=len(contract.clauses),
        )
        return contract

    @staticmethod
    def get_contract(db: Session, contract_id: uuid.UUID, tenant_id: str | None = None) -> Contract:
        """Retrieve a single contract with its clauses by ID, optionally scoped to tenant."""
        stmt = (
            select(Contract)
            .where(Contract.id == contract_id)
            .options(selectinload(Contract.clauses))
        )
        if tenant_id is not None:
            stmt = stmt.where(Contract.tenant_id == tenant_id)
        contract = db.execute(stmt).scalars().first()
        if contract is None:
            raise NotFoundError(
                detail=f"Contract with ID '{contract_id}' was not found.",
                code="CONTRACT_NOT_FOUND",
            )
        return contract

    @staticmethod
    def list_contracts(
        db: Session,
        vendor_id: str | None = None,
        account_id: str | None = None,
        is_active: bool | None = None,
        search: str | None = None,
        page: int = 1,
        page_size: int = 50,
        tenant_id: str = DEFAULT_TENANT_ID,
    ) -> tuple[list[Contract], int]:
        """List contracts matching filters with pagination, scoped to tenant."""
        filters = [Contract.tenant_id == tenant_id]
        if vendor_id:
            filters.append(Contract.vendor_id == vendor_id)
        if account_id:
            filters.append(Contract.account_id == account_id)
        if is_active is not None:
            filters.append(Contract.is_active.is_(is_active))
        if search:
            pattern = f"%{search}%"
            filters.append(
                or_(
                    Contract.name.ilike(pattern),
                    Contract.vendor_id.ilike(pattern),
                    Contract.account_id.ilike(pattern),
                )
            )

        count_stmt = select(func.count(Contract.id))
        query_stmt = (
            select(Contract)
            .options(selectinload(Contract.clauses))
            .order_by(Contract.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )

        if filters:
            where_clause = and_(*filters)
            count_stmt = count_stmt.where(where_clause)
            query_stmt = query_stmt.where(where_clause)

        total = db.execute(count_stmt).scalar() or 0
        contracts = list(db.execute(query_stmt).scalars().all())
        return contracts, total

    @staticmethod
    def update_contract(
        db: Session, contract_id: uuid.UUID, update_in: ContractUpdate, tenant_id: str | None = None
    ) -> Contract:
        """Update contract details or active state."""
        contract = ContractService.get_contract(db, contract_id, tenant_id=tenant_id)

        if update_in.is_active is not None and update_in.is_active != contract.is_active:
            if update_in.is_active:
                # Validate that reactivating won't cause overlap in tenant
                account_filter = (
                    Contract.account_id == contract.account_id
                    if contract.account_id is not None
                    else Contract.account_id.is_(None)
                )
                overlap_stmt = select(Contract).where(
                    and_(
                        Contract.tenant_id == contract.tenant_id,
                        Contract.id != contract.id,
                        Contract.vendor_id == contract.vendor_id,
                        account_filter,
                        Contract.is_active.is_(True),
                        Contract.effective_from <= contract.effective_to,
                        Contract.effective_to >= contract.effective_from,
                    )
                )
                existing = db.execute(overlap_stmt).scalars().first()
                if existing is not None:
                    raise ConflictError(
                        detail=(
                            f"Cannot activate contract: active contract '{existing.name}' "
                            f"({existing.id}) already covers this period for vendor "
                            f"'{contract.vendor_id}'."
                        ),
                        code="CONTRACT_OVERLAP",
                    )

            contract.is_active = update_in.is_active

        if update_in.name is not None:
            contract.name = update_in.name

        db.commit()
        db.refresh(contract)
        return contract

    @staticmethod
    def delete_contract(db: Session, contract_id: uuid.UUID, tenant_id: str | None = None) -> None:
        """Delete a contract and its clauses."""
        contract = ContractService.get_contract(db, contract_id, tenant_id=tenant_id)
        db.delete(contract)
        db.commit()
        logger.info(
            "contract_deleted",
            contract_id=str(contract_id),
            tenant_id=contract.tenant_id,
        )
