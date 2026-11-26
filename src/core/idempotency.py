from __future__ import annotations

import json
import threading
import time
from typing import Any

from src.config import get_settings
from src.core.logging import get_logger

logger = get_logger(__name__)


class IdempotencyStore:
    """Thread-safe idempotency store with Redis backend and in-memory TTL cache fallback.

    Ensures that retry requests containing identical Idempotency-Key headers
    return the previously recorded transaction payload without re-executing detection rules
    or creating duplicate anomalies.
    """

    _instance: IdempotencyStore | None = None
    _singleton_lock: threading.Lock = threading.Lock()

    def __init__(self) -> None:
        self._lock = threading.Lock()
        # In-memory storage: key -> (expires_at_epoch_float, payload_dict)
        self._memory_store: dict[str, tuple[float, dict[str, Any]]] = {}
        self._redis_client: Any | None = None

    @classmethod
    def get_instance(cls) -> IdempotencyStore:
        if cls._instance is None:
            with cls._singleton_lock:
                if cls._instance is None:
                    cls._instance = cls()
        return cls._instance

    def _get_redis_client(self) -> Any | None:
        settings = get_settings()
        if not getattr(settings, "REDIS_ENABLED", False):
            return None

        if self._redis_client is None:
            try:
                import redis

                self._redis_client = redis.Redis.from_url(
                    settings.REDIS_URL,
                    decode_responses=True,
                    socket_connect_timeout=1.0,
                    socket_timeout=1.0,
                )
                self._redis_client.ping()
            except Exception as exc:
                logger.warning("redis_idempotency_unavailable_fallback_to_memory", error=str(exc))
                self._redis_client = None

        return self._redis_client

    def _format_key(self, key: str, tenant_id: str) -> str:
        return f"idempotency:{tenant_id}:{key}"

    def get(self, key: str, tenant_id: str) -> dict[str, Any] | None:
        """Retrieves stored idempotent response payload if present and not expired."""
        full_key = self._format_key(key, tenant_id)
        redis_client = self._get_redis_client()

        if redis_client is not None:
            try:
                cached_json = redis_client.get(full_key)
                if cached_json:
                    return json.loads(cached_json)
            except Exception as exc:
                logger.warning("redis_idempotency_get_error", key=key, error=str(exc))

        # Check in-memory fallback
        now = time.time()
        with self._lock:
            entry = self._memory_store.get(full_key)
            if entry is not None:
                expires_at, payload = entry
                if now < expires_at:
                    return payload
                # Expired
                del self._memory_store[full_key]

        return None

    def set(
        self,
        key: str,
        tenant_id: str,
        payload: dict[str, Any],
        ttl_seconds: int = 86400,
    ) -> None:
        """Persists idempotent response payload for a tenant with expiration TTL."""
        full_key = self._format_key(key, tenant_id)
        redis_client = self._get_redis_client()

        if redis_client is not None:
            try:
                redis_client.setex(full_key, ttl_seconds, json.dumps(payload, default=str))
            except Exception as exc:
                logger.warning("redis_idempotency_set_error", key=key, error=str(exc))

        # Also populate in-memory store
        expires_at = time.time() + ttl_seconds
        with self._lock:
            self._memory_store[full_key] = (expires_at, payload)

    def clear(self) -> None:
        """Clears all cached idempotency keys (useful for tests)."""
        with self._lock:
            self._memory_store.clear()
        redis_client = self._get_redis_client()
        if redis_client is not None:
            try:
                keys = redis_client.keys("idempotency:*")
                if keys:
                    redis_client.delete(*keys)
            except Exception:
                pass
