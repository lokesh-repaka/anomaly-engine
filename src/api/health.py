from typing import Any

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.orm import Session

from src.api.deps import get_db, get_settings
from src.config import Settings
from src.database import check_database_connection

router = APIRouter(tags=["Health"])


@router.get(
    "/health",
    summary="Service Health Check",
    description=(
        "Returns service status and database connectivity. "
        "Responds with 200 if database is healthy, 503 otherwise."
    ),
    status_code=status.HTTP_200_OK,
    responses={
        200: {
            "description": "System is healthy and database is connected",
            "content": {
                "application/json": {
                    "example": {
                        "status": "healthy",
                        "database": "connected",
                        "version": "0.1.0",
                        "environment": "development",
                    }
                }
            },
        },
        503: {
            "description": "Database is unreachable",
            "content": {
                "application/json": {
                    "example": {
                        "status": "unhealthy",
                        "database": "disconnected",
                        "version": "0.1.0",
                        "environment": "development",
                    }
                }
            },
        },
    },
)
def health_check(
    response: Response,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict[str, Any]:
    is_db_connected = check_database_connection(db)

    payload = {
        "status": "healthy" if is_db_connected else "unhealthy",
        "database": "connected" if is_db_connected else "disconnected",
        "version": settings.APP_VERSION,
        "environment": settings.APP_ENV,
    }

    if not is_db_connected:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE

    return payload
