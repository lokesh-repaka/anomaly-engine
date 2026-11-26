from __future__ import annotations

import hashlib
import hmac
import json
import secrets
import time
import uuid
from datetime import UTC, datetime
from typing import Any

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from src.core.constants import DEFAULT_TENANT_ID
from src.core.errors import NotFoundError
from src.core.logging import get_logger
from src.database import SessionLocal
from src.models.anomaly import Anomaly
from src.models.webhook import WebhookSubscription
from src.schemas.webhook import (
    WebhookCreate,
    WebhookTestResponse,
    WebhookUpdate,
)

logger = get_logger(__name__)


class WebhookService:
    """Service orchestrating webhook registration, HMAC-SHA256 signing, and async event dispatch."""

    @staticmethod
    def sign_payload(payload_bytes: bytes, secret: str) -> str:
        """Generates an HMAC-SHA256 hex digest for request authentication."""
        return hmac.new(secret.encode("utf-8"), payload_bytes, hashlib.sha256).hexdigest()

    @staticmethod
    def verify_signature(payload_bytes: bytes, secret: str, signature: str) -> bool:
        """Constant-time verification of webhook signature."""
        expected = WebhookService.sign_payload(payload_bytes, secret)
        return hmac.compare_digest(expected, signature)

    @staticmethod
    def create_subscription(
        session: Session,
        payload: WebhookCreate,
        tenant_id: str = DEFAULT_TENANT_ID,
    ) -> WebhookSubscription:
        """Registers a new webhook endpoint scoped to a tenant."""
        secret = payload.secret or secrets.token_hex(32)
        sub = WebhookSubscription(
            tenant_id=tenant_id,
            url=str(payload.url),
            secret=secret,
            description=payload.description,
            event_types=payload.event_types,
            is_active=True,
        )
        session.add(sub)
        session.commit()
        session.refresh(sub)
        logger.info(
            "webhook_subscription_created",
            subscription_id=str(sub.id),
            tenant_id=sub.tenant_id,
            url=sub.url,
            event_types=sub.event_types,
        )
        return sub

    @staticmethod
    def list_subscriptions(
        session: Session,
        tenant_id: str = DEFAULT_TENANT_ID,
        is_active: bool | None = None,
    ) -> list[WebhookSubscription]:
        """Lists registered webhook subscriptions for a tenant."""
        stmt = (
            select(WebhookSubscription)
            .where(WebhookSubscription.tenant_id == tenant_id)
            .order_by(WebhookSubscription.created_at.desc())
        )
        if is_active is not None:
            stmt = stmt.where(WebhookSubscription.is_active == is_active)
        return list(session.scalars(stmt).all())

    @staticmethod
    def get_subscription(
        session: Session,
        subscription_id: uuid.UUID,
        tenant_id: str | None = None,
    ) -> WebhookSubscription:
        """Retrieves a single webhook subscription by UUID with optional tenant check."""
        sub = session.get(WebhookSubscription, subscription_id)
        if sub is None or (tenant_id is not None and sub.tenant_id != tenant_id):
            raise NotFoundError(
                f"Webhook subscription '{subscription_id}' was not found",
                code="WEBHOOK_NOT_FOUND",
            )
        return sub

    @staticmethod
    def update_subscription(
        session: Session,
        subscription_id: uuid.UUID,
        payload: WebhookUpdate,
        tenant_id: str | None = None,
    ) -> WebhookSubscription:
        """Updates subscription details or active toggle scoped to tenant."""
        sub = WebhookService.get_subscription(session, subscription_id, tenant_id=tenant_id)
        if payload.is_active is not None:
            sub.is_active = payload.is_active
            if payload.is_active:
                sub.failure_count = 0  # Reset failure count upon manual reactivation
        if payload.description is not None:
            sub.description = payload.description
        if payload.event_types is not None:
            sub.event_types = payload.event_types

        session.commit()
        session.refresh(sub)
        logger.info(
            "webhook_subscription_updated",
            subscription_id=str(sub.id),
            tenant_id=sub.tenant_id,
            is_active=sub.is_active,
        )
        return sub

    @staticmethod
    def delete_subscription(
        session: Session,
        subscription_id: uuid.UUID,
        tenant_id: str | None = None,
    ) -> None:
        """Deletes a webhook subscription scoped to tenant."""
        sub = WebhookService.get_subscription(session, subscription_id, tenant_id=tenant_id)
        session.delete(sub)
        session.commit()
        logger.info(
            "webhook_subscription_deleted",
            subscription_id=str(subscription_id),
            tenant_id=sub.tenant_id,
        )

    @staticmethod
    async def send_test_ping(
        session: Session,
        subscription_id: uuid.UUID,
        tenant_id: str | None = None,
    ) -> WebhookTestResponse:
        """Dispatches an immediate diagnostic test event to the webhook endpoint."""
        sub = WebhookService.get_subscription(session, subscription_id, tenant_id=tenant_id)
        ping_payload: dict[str, Any] = {
            "event": "ping",
            "delivery_id": str(uuid.uuid4()),
            "timestamp": datetime.now(UTC).isoformat(),
            "data": {
                "message": "Diagnostic test ping from Anomaly Detection Platform",
                "subscription_id": str(sub.id),
                "tenant_id": sub.tenant_id,
            },
        }
        body = json.dumps(ping_payload, separators=(",", ":")).encode("utf-8")
        sig = WebhookService.sign_payload(body, sub.secret)
        headers = {
            "Content-Type": "application/json",
            "X-Signature-SHA256": sig,
            "X-Event-Type": "ping",
            "X-Delivery-ID": ping_payload["delivery_id"],
        }

        start_time = time.perf_counter()
        status_code: int | None = None
        success = False
        message = ""

        try:
            async with httpx.AsyncClient(timeout=5.0) as client:
                resp = await client.post(sub.url, content=body, headers=headers)
                status_code = resp.status_code
                sub.last_delivery_at = datetime.now(UTC)
                sub.last_delivery_status = status_code
                if 200 <= status_code < 300:
                    success = True
                    message = f"Delivered successfully with HTTP {status_code}"
                else:
                    message = f"Endpoint returned non-success HTTP {status_code}"
        except Exception as exc:
            message = f"Delivery failed: {exc}"
            sub.last_delivery_at = datetime.now(UTC)
            sub.last_delivery_status = 500

        session.commit()
        duration_ms = round((time.perf_counter() - start_time) * 1000, 2)
        return WebhookTestResponse(
            success=success,
            status_code=status_code,
            duration_ms=duration_ms,
            message=message,
        )

    @staticmethod
    async def dispatch_critical_anomaly(
        anomaly_id: uuid.UUID,
        session_factory: sessionmaker[Session] | None = None,
    ) -> None:
        """Asynchronously delivers critical anomaly notifications to all subscribed active webhooks.

        Runs via FastAPI BackgroundTasks to guarantee zero latency penalty on ingestion.
        Strictly isolated to the tenant of the anomaly.
        """
        maker = session_factory or SessionLocal
        with maker() as session:
            anomaly = session.scalar(select(Anomaly).where(Anomaly.id == anomaly_id))
            if anomaly is None or anomaly.severity != "CRITICAL":
                return

            # Query active webhooks for this specific tenant only
            active_subs = list(
                session.scalars(
                    select(WebhookSubscription).where(
                        WebhookSubscription.is_active.is_(True),
                        WebhookSubscription.tenant_id == anomaly.tenant_id,
                    )
                ).all()
            )

            # Filter subscribers interested in critical anomalies
            subscribers = [
                sub
                for sub in active_subs
                if "anomaly.critical" in sub.event_types or "*" in sub.event_types
            ]

            if not subscribers:
                return

            tx = anomaly.transaction
            explanation_text = anomaly.explanation.explanation_text if anomaly.explanation else None

            payload_data: dict[str, Any] = {
                "event": "anomaly.critical",
                "delivery_id": str(uuid.uuid4()),
                "timestamp": datetime.now(UTC).isoformat(),
                "data": {
                    "anomaly_id": str(anomaly.id),
                    "transaction_ref": tx.transaction_ref if tx else None,
                    "account_id": anomaly.account_id,
                    "amount": float(tx.amount) if tx else None,
                    "currency": tx.currency if tx else "USD",
                    "severity": anomaly.severity,
                    "detection_method": anomaly.detection_method,
                    "details": anomaly.details,
                    "explanation": explanation_text,
                },
            }

            body = json.dumps(payload_data, separators=(",", ":")).encode("utf-8")

            async with httpx.AsyncClient(timeout=5.0) as http_client:
                for sub in subscribers:
                    sig = WebhookService.sign_payload(body, sub.secret)
                    headers = {
                        "Content-Type": "application/json",
                        "X-Signature-SHA256": sig,
                        "X-Event-Type": "anomaly.critical",
                        "X-Delivery-ID": payload_data["delivery_id"],
                    }
                    try:
                        resp = await http_client.post(sub.url, content=body, headers=headers)
                        sub.last_delivery_at = datetime.now(UTC)
                        sub.last_delivery_status = resp.status_code
                        if 200 <= resp.status_code < 300:
                            logger.info(
                                "webhook_delivered_success",
                                subscription_id=str(sub.id),
                                anomaly_id=str(anomaly.id),
                                status_code=resp.status_code,
                            )
                        else:
                            sub.failure_count += 1
                            logger.warning(
                                "webhook_delivery_failed_http",
                                subscription_id=str(sub.id),
                                anomaly_id=str(anomaly.id),
                                status_code=resp.status_code,
                            )
                    except Exception as exc:
                        sub.last_delivery_at = datetime.now(UTC)
                        sub.last_delivery_status = 500
                        sub.failure_count += 1
                        logger.warning(
                            "webhook_delivery_failed_network",
                            subscription_id=str(sub.id),
                            anomaly_id=str(anomaly.id),
                            error=str(exc),
                        )

                    # Auto-circuit-breaker: deactivate if too many consecutive failures
                    if sub.failure_count >= 10:
                        sub.is_active = False
                        logger.error(
                            "webhook_subscription_auto_deactivated",
                            subscription_id=str(sub.id),
                            failures=sub.failure_count,
                        )

            session.commit()
