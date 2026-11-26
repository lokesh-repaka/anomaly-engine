import time
import uuid
from collections.abc import Callable
from typing import cast

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.base import BaseHTTPMiddleware

from src.core.errors import AppError, TooManyRequestsError, build_rfc7807_response
from src.core.logging import get_logger, request_id_ctx
from src.core.rate_limit import rate_limiter
from src.core.security import verify_api_key

logger = get_logger(__name__)


class SecurityAndRateLimitMiddleware(BaseHTTPMiddleware):
    """Middleware enforcing API Key authentication (NFR-402) and rate limiting (NFR-404)."""

    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        try:
            verify_api_key(request)
            rate_limiter.check_rate_limit(request)
        except AppError as exc:
            headers = {}
            if isinstance(exc, TooManyRequestsError):
                headers["Retry-After"] = str(exc.retry_after)

            return cast(
                Response,
                build_rfc7807_response(
                    status_code=exc.status_code,
                    title=exc.title,
                    detail=exc.detail,
                    error_type=exc.error_type,
                    instance=request.url.path,
                    code=exc.code,
                    headers=headers if headers else None,
                ),
            )

        return cast(Response, await call_next(request))


class RequestContextMiddleware(BaseHTTPMiddleware):
    """Middleware for propagating X-Request-ID and structured timing logging."""

    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        # Extract or generate correlation ID
        request_id = request.headers.get("X-Request-ID") or str(uuid.uuid4())
        token = request_id_ctx.set(request_id)

        start_time = time.perf_counter()
        logger.info(
            "request_started",
            method=request.method,
            path=request.url.path,
            client_ip=request.client.host if request.client else None,
        )

        try:
            response = await call_next(request)
            duration_ms = round((time.perf_counter() - start_time) * 1000, 2)

            response.headers["X-Request-ID"] = request_id

            logger.info(
                "request_completed",
                method=request.method,
                path=request.url.path,
                status_code=response.status_code,
                duration_ms=duration_ms,
            )
            return cast(Response, response)
        except Exception as exc:
            duration_ms = round((time.perf_counter() - start_time) * 1000, 2)
            logger.error(
                "request_failed",
                method=request.method,
                path=request.url.path,
                duration_ms=duration_ms,
                error=str(exc),
            )
            raise
        finally:
            request_id_ctx.reset(token)


def register_middleware(app: FastAPI) -> None:
    """Registers core application middlewares.

    RequestContextMiddleware is added after Security to wrap downstream middlewares.
    CORSMiddleware is added last so it is the outermost wrapper handling preflight requests.
    """
    app.add_middleware(SecurityAndRateLimitMiddleware)
    app.add_middleware(RequestContextMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=["X-Request-ID", "Content-Disposition"],
    )
