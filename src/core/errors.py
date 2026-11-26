from datetime import UTC, datetime
from typing import Any

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from src.core.logging import get_logger, request_id_ctx

logger = get_logger(__name__)


class AppError(Exception):
    """Base application exception supporting RFC 7807 Problem Details."""

    def __init__(
        self,
        detail: str,
        status_code: int = status.HTTP_500_INTERNAL_SERVER_ERROR,
        title: str = "Internal Server Error",
        error_type: str = "about:blank",
        invalid_params: list[dict[str, Any]] | None = None,
        code: str | None = None,
    ):
        super().__init__(detail)
        self.detail = detail
        self.status_code = status_code
        self.title = title
        self.error_type = error_type
        self.invalid_params = invalid_params
        self.code = code


class NotFoundError(AppError):
    def __init__(
        self,
        detail: str = "The requested resource was not found",
        code: str = "RESOURCE_NOT_FOUND",
    ):
        super().__init__(
            detail=detail,
            status_code=status.HTTP_404_NOT_FOUND,
            title="Resource Not Found",
            error_type="https://api.anomalyplatform.com/errors/not-found",
            code=code,
        )


class BadRequestError(AppError):
    def __init__(
        self,
        detail: str = "Invalid request payload or parameters",
        code: str = "BAD_REQUEST",
    ):
        super().__init__(
            detail=detail,
            status_code=status.HTTP_400_BAD_REQUEST,
            title="Bad Request",
            error_type="https://api.anomalyplatform.com/errors/bad-request",
            code=code,
        )


class ConflictError(AppError):
    def __init__(self, detail: str = "Resource conflict occurred", code: str = "CONFLICT"):
        super().__init__(
            detail=detail,
            status_code=status.HTTP_409_CONFLICT,
            title="Conflict",
            error_type="https://api.anomalyplatform.com/errors/conflict",
            code=code,
        )


class ServiceUnavailableError(AppError):
    def __init__(
        self,
        detail: str = "A dependent service is currently unavailable",
        code: str = "SERVICE_UNAVAILABLE",
    ):
        super().__init__(
            detail=detail,
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            title="Service Unavailable",
            error_type="https://api.anomalyplatform.com/errors/service-unavailable",
            code=code,
        )


class UnauthorizedError(AppError):
    def __init__(
        self,
        detail: str = "Authentication required or invalid credentials",
        code: str = "UNAUTHORIZED",
    ):
        super().__init__(
            detail=detail,
            status_code=status.HTTP_401_UNAUTHORIZED,
            title="Unauthorized",
            error_type="https://api.anomalyplatform.com/errors/unauthorized",
            code=code,
        )


class ForbiddenError(AppError):
    def __init__(
        self,
        detail: str = "Access to the requested resource is forbidden",
        code: str = "FORBIDDEN",
    ):
        super().__init__(
            detail=detail,
            status_code=status.HTTP_403_FORBIDDEN,
            title="Forbidden",
            error_type="https://api.anomalyplatform.com/errors/forbidden",
            code=code,
        )


class TooManyRequestsError(AppError):
    def __init__(
        self,
        detail: str = "Rate limit exceeded. Please retry later.",
        code: str = "TOO_MANY_REQUESTS",
        retry_after: int = 60,
    ):
        super().__init__(
            detail=detail,
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            title="Too Many Requests",
            error_type="https://api.anomalyplatform.com/errors/rate-limit-exceeded",
            code=code,
        )
        self.retry_after = retry_after


class LLMClientError(AppError):
    """Raised when an external LLM provider fails, times out, or returns an invalid response."""

    def __init__(
        self,
        detail: str = "Upstream LLM provider error",
        code: str = "LLM_PROVIDER_ERROR",
        status_code: int = status.HTTP_502_BAD_GATEWAY,
    ):
        super().__init__(
            detail=detail,
            status_code=status_code,
            title="Bad Gateway",
            error_type="https://api.anomalyplatform.com/errors/llm-provider-error",
            code=code,
        )


def build_rfc7807_response(
    status_code: int,
    title: str,
    detail: str,
    error_type: str,
    instance: str,
    invalid_params: list[dict[str, Any]] | None = None,
    code: str | None = None,
    headers: dict[str, str] | None = None,
) -> JSONResponse:
    content: dict[str, Any] = {
        "type": error_type,
        "title": title,
        "status": status_code,
        "detail": detail,
        "instance": instance,
        "timestamp": datetime.now(UTC).isoformat(),
    }
    if code:
        content["code"] = code
    req_id = request_id_ctx.get()
    if req_id:
        content["request_id"] = req_id
    if invalid_params is not None:
        content["invalid_params"] = invalid_params

    resp_headers = {"Content-Type": "application/problem+json"}
    if headers:
        resp_headers.update(headers)

    return JSONResponse(
        status_code=status_code,
        content=content,
        headers=resp_headers,
    )


def register_error_handlers(app: FastAPI) -> None:
    """Registers standard RFC 7807 problem details exception handlers on the FastAPI app."""

    @app.exception_handler(AppError)
    async def app_error_handler(request: Request, exc: AppError) -> JSONResponse:
        logger.warning(
            "app_error_occurred",
            status_code=exc.status_code,
            title=exc.title,
            detail=exc.detail,
            path=request.url.path,
        )
        headers = {}
        if isinstance(exc, TooManyRequestsError):
            headers["Retry-After"] = str(exc.retry_after)

        return build_rfc7807_response(
            status_code=exc.status_code,
            title=exc.title,
            detail=exc.detail,
            error_type=exc.error_type,
            instance=request.url.path,
            invalid_params=exc.invalid_params,
            code=exc.code,
            headers=headers if headers else None,
        )

    @app.exception_handler(RequestValidationError)
    async def validation_error_handler(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        invalid_params = []
        for err in exc.errors():
            loc = " -> ".join(str(item) for item in err.get("loc", []))
            invalid_params.append(
                {
                    "name": loc,
                    "reason": err.get("msg", "Validation failed"),
                    "type": err.get("type", "value_error"),
                }
            )
        logger.warning(
            "request_validation_failed",
            path=request.url.path,
            invalid_params=invalid_params,
        )
        return build_rfc7807_response(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            title="Unprocessable Entity",
            detail="Request validation failed against schema constraints.",
            error_type="https://api.anomaly.io/errors/validation-failed",
            instance=request.url.path,
            invalid_params=invalid_params,
        )

    @app.exception_handler(StarletteHTTPException)
    async def http_exception_handler(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        logger.warning(
            "http_exception_occurred",
            status_code=exc.status_code,
            detail=exc.detail,
            path=request.url.path,
        )
        return build_rfc7807_response(
            status_code=exc.status_code,
            title=getattr(exc, "title", "HTTP Exception"),
            detail=exc.detail,
            error_type="about:blank",
            instance=request.url.path,
        )

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
        logger.exception(
            "unhandled_server_exception",
            error=str(exc),
            path=request.url.path,
        )
        return build_rfc7807_response(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            title="Internal Server Error",
            detail="An unexpected internal server error occurred.",
            error_type="https://api.anomaly.io/errors/internal-error",
            instance=request.url.path,
        )
