from __future__ import annotations

import math
import threading
import time
from collections import defaultdict
from typing import TYPE_CHECKING, Any

from src.config import get_settings
from src.core.errors import TooManyRequestsError
from src.core.logging import get_logger

if TYPE_CHECKING:
    from fastapi import Request

logger = get_logger(__name__)


class SlidingWindowRateLimiter:
    """Thread-safe sliding window rate limiter with Redis distributed backend
    and in-memory fallback.
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        # In-memory mapping: (client_id, category) -> list of timestamp floats
        self._history: dict[tuple[str, str], list[float]] = defaultdict(list)
        self._redis_client: Any | None = None

    def _get_redis_client(self) -> Any | None:
        """Lazily initializes and caches Redis client if REDIS_ENABLED is true."""
        settings = get_settings()
        if not settings.REDIS_ENABLED:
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
                logger.info("redis_rate_limiter_connected", url=settings.REDIS_URL)
            except Exception as exc:
                logger.warning("redis_rate_limiter_unavailable", error=str(exc))
                self._redis_client = None

        return self._redis_client

    def reset(self) -> None:
        """Clear all rate-limiting histories (useful for testing)."""
        with self._lock:
            self._history.clear()
        if self._redis_client is not None:
            try:
                self._redis_client.flushdb()
            except Exception:
                pass

    def check_rate_limit(self, request: Request) -> None:
        """Evaluates request rate limits against client IP / API key.

        Raises:
            TooManyRequestsError: If client has exceeded the category's request budget.
        """
        settings = get_settings()
        if not settings.RATE_LIMIT_ENABLED:
            return

        path = request.url.path
        # Health check and documentation are always unlimited
        if (
            path == "/health"
            or path.startswith("/docs")
            or path.startswith("/redoc")
            or path == "/openapi.json"
            or path.startswith("/api/v1/jobs")
        ):
            return

        # Determine endpoint category and limit
        if path.startswith("/api/v1/transactions"):
            category = "INGESTION"
            limit = settings.RATE_LIMIT_TRANSACTIONS_PER_MINUTE
        else:
            category = "GENERAL"
            limit = settings.RATE_LIMIT_GENERAL_PER_MINUTE

        window_seconds = 60.0
        now = time.time()

        # Identify client by API Key header if available, else by client IP
        api_key = request.headers.get("X-API-Key")
        if api_key:
            client_id = f"key:{api_key[:8]}"
        else:
            client_host = request.client.host if request.client else "unknown"
            client_id = f"ip:{client_host}"

        # Attempt Redis distributed rate limiting if configured
        redis_client = self._get_redis_client()
        if redis_client is not None:
            try:
                self._check_redis_limit(
                    redis_client=redis_client,
                    client_id=client_id,
                    category=category,
                    limit=limit,
                    now=now,
                    window_seconds=window_seconds,
                    path=path,
                )
                return
            except TooManyRequestsError:
                raise
            except Exception as exc:
                logger.warning("redis_rate_limit_fallback_to_memory", error=str(exc))

        # Fallback to thread-safe in-memory sliding window
        self._check_in_memory_limit(
            client_id=client_id,
            category=category,
            limit=limit,
            now=now,
            window_seconds=window_seconds,
            path=path,
        )

    def _check_redis_limit(
        self,
        redis_client: Any,
        client_id: str,
        category: str,
        limit: int,
        now: float,
        window_seconds: float,
        path: str,
    ) -> None:
        """Executes atomic Redis sliding window check using sorted sets."""
        key = f"ratelimit:{client_id}:{category}"
        cutoff = now - window_seconds

        pipe = redis_client.pipeline()
        pipe.zremrangebyscore(key, 0, cutoff)
        pipe.zcard(key)
        pipe.zrange(key, 0, 0, withscores=True)
        _, current_count, earliest_tuples = pipe.execute()

        if current_count >= limit:
            earliest = float(earliest_tuples[0][1]) if earliest_tuples else now
            retry_after = max(1, math.ceil(earliest + window_seconds - now))
            logger.warning(
                "rate_limit_exceeded_redis",
                client_id=client_id,
                category=category,
                limit=limit,
                retry_after=retry_after,
                path=path,
            )
            raise TooManyRequestsError(
                detail=(
                    f"Rate limit exceeded for endpoint category '{category}'. "
                    f"Maximum allowed is {limit} requests per minute."
                ),
                retry_after=retry_after,
            )

        # Record new hit in window
        pipe = redis_client.pipeline()
        pipe.zadd(key, {f"{now}_{client_id}": now})
        pipe.expire(key, int(window_seconds) + 10)
        pipe.execute()

    def _check_in_memory_limit(
        self,
        client_id: str,
        category: str,
        limit: int,
        now: float,
        window_seconds: float,
        path: str,
    ) -> None:
        """In-memory sliding window check with thread-locking."""
        bucket_key = (client_id, category)
        with self._lock:
            timestamps = self._history[bucket_key]
            cutoff = now - window_seconds
            valid_timestamps = [t for t in timestamps if t > cutoff]

            if len(valid_timestamps) >= limit:
                earliest = valid_timestamps[0]
                retry_after = max(1, math.ceil(earliest + window_seconds - now))
                self._history[bucket_key] = valid_timestamps
                logger.warning(
                    "rate_limit_exceeded",
                    client_id=client_id,
                    category=category,
                    limit=limit,
                    retry_after=retry_after,
                    path=path,
                )
                raise TooManyRequestsError(
                    detail=(
                        f"Rate limit exceeded for endpoint category '{category}'. "
                        f"Maximum allowed is {limit} requests per minute."
                    ),
                    retry_after=retry_after,
                )

            valid_timestamps.append(now)
            self._history[bucket_key] = valid_timestamps


# Global singleton rate limiter
rate_limiter = SlidingWindowRateLimiter()
