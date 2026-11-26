from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Annotated, Any

import jwt
from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field

from src.config import get_settings
from src.core.constants import DEFAULT_TENANT_ID, UserRole
from src.core.errors import ForbiddenError, UnauthorizedError
from src.core.logging import get_logger

logger = get_logger(__name__)

security_bearer = HTTPBearer(auto_error=False)


class AuthenticatedUser(BaseModel):
    username: str = Field(..., description="Authenticated principal name")
    role: UserRole = Field(..., description="Assigned role")
    tenant_id: str = Field(default=DEFAULT_TENANT_ID, description="Scoped tenant")


def create_access_token(
    username: str,
    role: UserRole,
    tenant_id: str = DEFAULT_TENANT_ID,
    expires_delta: timedelta | None = None,
) -> str:
    """Generates an HMAC-signed JWT containing role and tenant claims."""
    settings = get_settings()
    now = datetime.now(UTC)
    if expires_delta is not None:
        expire = now + expires_delta
    else:
        expire = now + timedelta(minutes=settings.JWT_EXPIRATION_MINUTES)

    payload: dict[str, Any] = {
        "sub": username,
        "role": role.value if isinstance(role, UserRole) else str(role),
        "tenant_id": tenant_id,
        "iat": int(now.timestamp()),
        "exp": int(expire.timestamp()),
    }
    return jwt.encode(payload, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)


def decode_access_token(token: str) -> dict[str, Any]:
    """Validates signature and expiration of JWT, returning decoded claims."""
    settings = get_settings()
    try:
        claims = jwt.decode(
            token,
            settings.JWT_SECRET_KEY,
            algorithms=[settings.JWT_ALGORITHM],
        )
        return claims
    except jwt.ExpiredSignatureError as exc:
        raise UnauthorizedError("Token has expired", code="TOKEN_EXPIRED") from exc
    except jwt.PyJWTError as exc:
        raise UnauthorizedError(
            f"Invalid authentication token: {exc}", code="INVALID_TOKEN"
        ) from exc


def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(security_bearer)],
) -> AuthenticatedUser:
    """Dependency extracting AuthenticatedUser from Bearer JWT.

    If RBAC_ENABLED is False and no token is passed, falls back to a default anonymous admin user.
    """
    settings = get_settings()

    if credentials is not None and credentials.credentials:
        claims = decode_access_token(credentials.credentials)
        role_str = str(claims.get("role", UserRole.ADMIN.value)).upper()
        try:
            role = UserRole(role_str)
        except ValueError:
            role = UserRole.AUDITOR

        return AuthenticatedUser(
            username=claims.get("sub", "unknown"),
            role=role,
            tenant_id=claims.get("tenant_id", DEFAULT_TENANT_ID),
        )

    if settings.RBAC_ENABLED:
        raise UnauthorizedError("Bearer token required for authentication", code="AUTH_REQUIRED")

    # Permissive fallback for single-tenant local/test environments
    return AuthenticatedUser(
        username="anonymous",
        role=UserRole.ADMIN,
        tenant_id=DEFAULT_TENANT_ID,
    )


def require_roles(*allowed_roles: UserRole) -> Callable[[AuthenticatedUser], AuthenticatedUser]:
    """Dependency factory enforcing that the principal possesses one of allowed_roles."""

    def role_guard(
        user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    ) -> AuthenticatedUser:
        settings = get_settings()
        # If RBAC is globally disabled and user is anonymous fallback, allow all
        if not settings.RBAC_ENABLED and user.username == "anonymous":
            return user

        if user.role not in allowed_roles:
            raise ForbiddenError(
                f"User with role '{user.role.value}' is not authorized to access this resource. "
                f"Required role(s): {[r.value for r in allowed_roles]}",
                code="INSUFFICIENT_PERMISSIONS",
            )
        return user

    return role_guard
