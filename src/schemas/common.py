from __future__ import annotations

from typing import Generic, TypeVar

from pydantic import BaseModel, ConfigDict, Field

T = TypeVar("T")


class PaginationMeta(BaseModel):
    """Metadata for paginated collection responses."""

    model_config = ConfigDict(from_attributes=True)

    total: int = Field(..., description="Total items matching filter criteria")
    page: int = Field(..., description="Current page number (1-indexed)")
    page_size: int = Field(..., description="Items per page")
    has_next: bool = Field(..., description="Whether subsequent pages exist")


class PaginatedResponse(BaseModel, Generic[T]):
    """Generic envelope for paginated list endpoints."""

    model_config = ConfigDict(from_attributes=True)

    items: list[T]
    pagination: PaginationMeta
