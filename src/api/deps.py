from __future__ import annotations

import re

import structlog
from fastapi import Depends, Header, HTTPException, status
from sqlalchemy.orm import Session

from src.config import Settings, get_settings
from src.core.constants import DEFAULT_TENANT_ID
from src.database import get_db

TENANT_ID_REGEX = re.compile(r"^[a-zA-Z0-9_-]{1,64}$")


def get_current_tenant(
    x_tenant_id: str | None = Header(None, alias="X-Tenant-ID"),
    authorization: str | None = Header(None, alias="Authorization"),
) -> str:
    """Extracts and validates tenant_id from X-Tenant-ID header and/or JWT bearer token.

    - Reconciles JWT tenant claim with X-Tenant-ID if both provided (rejects
      mismatched attempts with 403).
    - Infers tenant from JWT if X-Tenant-ID is omitted.
    - Defaults to DEFAULT_TENANT_ID ('default-tenant') if neither is provided.
    """
    token_tenant: str | None = None
    if authorization and authorization.lower().startswith("bearer "):
        raw_token = authorization.split(" ", 1)[1].strip()
        if raw_token:
            try:
                from src.core.auth import decode_access_token

                claims = decode_access_token(raw_token)
                token_tenant = claims.get("tenant_id")
            except Exception:
                # Let get_current_user handle invalid/expired token exceptions on protected routes
                pass

    clean_x_tenant = x_tenant_id.strip() if x_tenant_id else None

    if clean_x_tenant and not TENANT_ID_REGEX.match(clean_x_tenant):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=(
                f"Invalid X-Tenant-ID format '{clean_x_tenant}'. "
                "Must be 1-64 alphanumeric characters, underscores, or hyphens."
            ),
        )

    if clean_x_tenant and token_tenant and clean_x_tenant != token_tenant:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=(
                f"Tenant mismatch: X-Tenant-ID '{clean_x_tenant}' "
                f"does not match token tenant '{token_tenant}'"
            ),
        )

    tenant_id = clean_x_tenant or token_tenant or DEFAULT_TENANT_ID

    # Bind tenant_id to structlog context for request tracing
    structlog.contextvars.bind_contextvars(tenant_id=tenant_id)
    return tenant_id


__all__ = [
    "DEFAULT_TENANT_ID",
    "Depends",
    "Session",
    "Settings",
    "get_current_tenant",
    "get_db",
    "get_settings",
]
