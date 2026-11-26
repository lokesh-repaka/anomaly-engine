from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.orm import Session

from src.api.deps import get_current_tenant, get_db
from src.core.auth import AuthenticatedUser, require_roles
from src.core.constants import UserRole
from src.schemas.webhook import (
    WebhookCreate,
    WebhookResponse,
    WebhookTestResponse,
    WebhookUpdate,
)
from src.services.webhook_service import WebhookService

router = APIRouter(prefix="/webhooks", tags=["Webhooks & Notifications"])


@router.post(
    "",
    response_model=WebhookResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create webhook subscription",
    description="Registers an external URL to receive HMAC-signed anomaly notifications.",
)
def create_webhook(
    payload: WebhookCreate,
    db: Annotated[Session, Depends(get_db)],
    tenant_id: Annotated[str, Depends(get_current_tenant)],
    _user: Annotated[AuthenticatedUser, Depends(require_roles(UserRole.ADMIN))],
) -> WebhookResponse:
    """Creates a new webhook subscription."""
    sub = WebhookService.create_subscription(session=db, payload=payload, tenant_id=tenant_id)
    return WebhookResponse.model_validate(sub)


@router.get(
    "",
    response_model=list[WebhookResponse],
    status_code=status.HTTP_200_OK,
    summary="List webhook subscriptions",
    description="Retrieves all registered webhook subscriptions with optional active state filter.",
)
def list_webhooks(
    db: Annotated[Session, Depends(get_db)],
    tenant_id: Annotated[str, Depends(get_current_tenant)],
    _user: Annotated[
        AuthenticatedUser,
        Depends(require_roles(UserRole.ADMIN, UserRole.AUDITOR)),
    ],
    is_active: Annotated[bool | None, Query(description="Filter by active status")] = None,
) -> list[WebhookResponse]:
    """Lists registered webhooks."""
    subs = WebhookService.list_subscriptions(session=db, tenant_id=tenant_id, is_active=is_active)
    return [WebhookResponse.model_validate(s) for s in subs]


@router.get(
    "/{id}",
    response_model=WebhookResponse,
    status_code=status.HTTP_200_OK,
    summary="Get webhook subscription",
    description="Retrieves details of a specific webhook subscription by UUID.",
)
def get_webhook(
    id: uuid.UUID,
    db: Annotated[Session, Depends(get_db)],
    tenant_id: Annotated[str, Depends(get_current_tenant)],
    _user: Annotated[
        AuthenticatedUser,
        Depends(require_roles(UserRole.ADMIN, UserRole.AUDITOR)),
    ],
) -> WebhookResponse:
    """Retrieves a single webhook subscription."""
    sub = WebhookService.get_subscription(session=db, subscription_id=id, tenant_id=tenant_id)
    return WebhookResponse.model_validate(sub)


@router.patch(
    "/{id}",
    response_model=WebhookResponse,
    status_code=status.HTTP_200_OK,
    summary="Update webhook subscription",
    description="Updates subscription description, event types, or active status.",
)
def update_webhook(
    id: uuid.UUID,
    payload: WebhookUpdate,
    db: Annotated[Session, Depends(get_db)],
    tenant_id: Annotated[str, Depends(get_current_tenant)],
    _user: Annotated[AuthenticatedUser, Depends(require_roles(UserRole.ADMIN))],
) -> WebhookResponse:
    """Updates a webhook subscription."""
    sub = WebhookService.update_subscription(
        session=db, subscription_id=id, payload=payload, tenant_id=tenant_id
    )
    return WebhookResponse.model_validate(sub)


@router.delete(
    "/{id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete webhook subscription",
    description="Deletes a webhook subscription by UUID.",
)
def delete_webhook(
    id: uuid.UUID,
    db: Annotated[Session, Depends(get_db)],
    tenant_id: Annotated[str, Depends(get_current_tenant)],
    _user: Annotated[AuthenticatedUser, Depends(require_roles(UserRole.ADMIN))],
) -> Response:
    """Deletes a webhook subscription."""
    WebhookService.delete_subscription(session=db, subscription_id=id, tenant_id=tenant_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/{id}/test",
    response_model=WebhookTestResponse,
    status_code=status.HTTP_200_OK,
    summary="Test webhook delivery",
    description="Sends an immediate diagnostic test event to the registered endpoint.",
)
async def test_webhook(
    id: uuid.UUID,
    db: Annotated[Session, Depends(get_db)],
    tenant_id: Annotated[str, Depends(get_current_tenant)],
    _user: Annotated[AuthenticatedUser, Depends(require_roles(UserRole.ADMIN))],
) -> WebhookTestResponse:
    """Dispatches a test event to verify endpoint connectivity."""
    return await WebhookService.send_test_ping(session=db, subscription_id=id, tenant_id=tenant_id)
