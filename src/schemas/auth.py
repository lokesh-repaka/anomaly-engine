from __future__ import annotations

from pydantic import BaseModel, Field

from src.core.constants import DEFAULT_TENANT_ID, UserRole


class TokenCreateRequest(BaseModel):
    username: str = Field(
        ..., min_length=1, max_length=128, description="User or service identifier"
    )
    role: UserRole = Field(default=UserRole.ADMIN, description="Role to bind to token")
    tenant_id: str = Field(
        default=DEFAULT_TENANT_ID, min_length=1, max_length=64, description="Tenant scope"
    )


class TokenResponse(BaseModel):
    access_token: str = Field(..., description="JWT Bearer access token")
    token_type: str = Field(default="bearer", description="Token scheme")
    role: str = Field(..., description="Assigned role")
    tenant_id: str = Field(..., description="Scoped tenant identifier")
    expires_in: int = Field(..., description="Token lifespan in seconds")


class UserMeResponse(BaseModel):
    username: str = Field(..., description="Authenticated user or service")
    role: str = Field(..., description="Assigned role")
    tenant_id: str = Field(..., description="Current tenant identifier")
