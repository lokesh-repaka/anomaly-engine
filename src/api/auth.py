from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, status

from src.config import get_settings
from src.core.auth import AuthenticatedUser, create_access_token, get_current_user
from src.schemas.auth import TokenCreateRequest, TokenResponse, UserMeResponse

router = APIRouter(prefix="/auth", tags=["Authentication & RBAC"])


@router.post(
    "/token",
    response_model=TokenResponse,
    status_code=status.HTTP_200_OK,
    summary="Generate access token",
    description=(
        "Generates an HMAC-SHA256 signed JWT access token embedded with user role and tenant_id."
    ),
)
def create_token(payload: TokenCreateRequest) -> TokenResponse:
    """Issues a signed JWT token for the requested role and tenant."""
    settings = get_settings()
    token = create_access_token(
        username=payload.username,
        role=payload.role,
        tenant_id=payload.tenant_id,
    )
    return TokenResponse(
        access_token=token,
        token_type="bearer",
        role=payload.role.value,
        tenant_id=payload.tenant_id,
        expires_in=settings.JWT_EXPIRATION_MINUTES * 60,
    )


@router.get(
    "/me",
    response_model=UserMeResponse,
    status_code=status.HTTP_200_OK,
    summary="Get current user identity",
    description="Introspects bearer token and returns decoded identity, role, and tenant.",
)
def get_me(user: Annotated[AuthenticatedUser, Depends(get_current_user)]) -> UserMeResponse:
    """Returns the authenticated principal details."""
    return UserMeResponse(
        username=user.username,
        role=user.role.value,
        tenant_id=user.tenant_id,
    )
