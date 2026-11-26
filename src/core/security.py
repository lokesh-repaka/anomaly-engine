from __future__ import annotations

import hashlib
import hmac
from typing import TYPE_CHECKING

from src.config import get_settings
from src.core.errors import UnauthorizedError
from src.core.logging import get_logger

if TYPE_CHECKING:
    from fastapi import Request

logger = get_logger(__name__)

EXEMPT_PATHS: set[str] = {
    "/health",
    "/docs",
    "/redoc",
    "/openapi.json",
}


def hash_api_key(raw_key: str) -> str:
    """Computes a deterministic SHA-256 hex digest for an API key."""
    return hashlib.sha256(raw_key.strip().encode("utf-8")).hexdigest()


def get_valid_api_key_hashes() -> set[str]:
    """Retrieves hashed representations of configured valid API keys."""
    settings = get_settings()
    keys = [k.strip() for k in settings.API_KEYS.split(",") if k.strip()]
    return {hash_api_key(k) for k in keys}


def verify_api_key(request: Request) -> str | None:
    """FastAPI dependency / check that verifies the X-API-Key header.

    Bypasses authentication if:
    - settings.API_AUTH_ENABLED is False (e.g. during local tests)
    - the path is explicitly exempt (/health, /docs, etc.)
    """
    settings = get_settings()

    # If auth is globally disabled or OPTIONS preflight, permit traffic
    if not settings.API_AUTH_ENABLED or request.method == "OPTIONS":
        return None

    path = request.url.path
    if path in EXEMPT_PATHS or path.startswith("/docs") or path.startswith("/redoc"):
        return None

    client_host = request.client.host if request.client else None
    api_key = request.headers.get("X-API-Key")
    if not api_key:
        logger.warning("api_key_missing", path=path, client_host=client_host)
        raise UnauthorizedError(
            detail="Missing required API key. Please provide the 'X-API-Key' request header.",
            code="MISSING_API_KEY",
        )

    provided_hash = hash_api_key(api_key)
    valid_hashes = get_valid_api_key_hashes()

    is_valid = any(hmac.compare_digest(provided_hash, v_hash) for v_hash in valid_hashes)
    if not is_valid:
        logger.warning("api_key_invalid", path=path, client_host=client_host)
        raise UnauthorizedError(
            detail="The provided API key is invalid or unrecognized.",
            code="INVALID_API_KEY",
        )

    return api_key
