from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from src.core.constants import ClauseType, Severity


class ContractClauseCreate(BaseModel):
    """Schema for adding a clause to a contract."""

    clause_type: ClauseType = Field(
        ...,
        description="Type of contract clause (e.g., MAX_AMOUNT, MAX_UNIT_PRICE, DISCOUNT_RATE)",
        examples=[ClauseType.MAX_AMOUNT],
    )
    parameter_name: str = Field(
        ...,
        min_length=1,
        max_length=64,
        description="Attribute or parameter evaluated by this clause",
        examples=["max_transaction_amount"],
    )
    parameter_value: Decimal = Field(
        ...,
        gt=0,
        description="Threshold or agreed value",
        examples=[Decimal("5000.00")],
    )
    severity: Severity = Field(
        default=Severity.HIGH,
        description="Severity of the anomaly triggered if this clause is violated",
        examples=[Severity.HIGH],
    )


class ContractClauseResponse(BaseModel):
    """Full representation of a contract clause."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    contract_id: uuid.UUID
    clause_type: str
    severity: str
    parameter_name: str
    parameter_value: Decimal
    created_at: datetime


class ContractCreate(BaseModel):
    """Schema for registering a new vendor/account contract."""

    name: str = Field(
        ...,
        min_length=1,
        max_length=128,
        description="Descriptive name of the contractual agreement",
        examples=["Acme Corp Enterprise Master Agreement"],
    )
    vendor_id: str = Field(
        ...,
        min_length=1,
        max_length=128,
        description="Unique identifier or name of the vendor",
        examples=["vendor-acme-corp"],
    )
    account_id: str | None = Field(
        default=None,
        max_length=64,
        description="Optional internal account ID this contract is scoped to",
        examples=["acc-enterprise-01"],
    )
    effective_from: datetime = Field(
        ...,
        description="Timestamp when the contract becomes active",
    )
    effective_to: datetime = Field(
        ...,
        description="Timestamp when the contract expires",
    )
    is_active: bool = Field(
        default=True,
        description="Whether the contract is active for anomaly evaluation",
    )
    clauses: list[ContractClauseCreate] = Field(
        default_factory=list,
        description="List of clauses and constraints defined by this contract",
    )

    @model_validator(mode="after")
    def validate_dates(self) -> ContractCreate:
        if self.effective_to <= self.effective_from:
            raise ValueError("effective_to must be strictly greater than effective_from")
        return self


class ContractUpdate(BaseModel):
    """Schema for updating contract status or details."""

    name: str | None = Field(default=None, min_length=1, max_length=128)
    is_active: bool | None = Field(default=None)


class ContractResponse(BaseModel):
    """Full representation of a contract with nested clauses."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    vendor_id: str
    account_id: str | None = None
    effective_from: datetime
    effective_to: datetime
    is_active: bool
    clauses: list[ContractClauseResponse] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime
