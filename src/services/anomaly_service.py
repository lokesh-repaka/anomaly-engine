from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import func, select

from src.core.constants import DEFAULT_TENANT_ID, AnomalyStatus
from src.core.errors import ConflictError, NotFoundError
from src.models.anomaly import Anomaly
from src.models.feedback import AnomalyFeedback
from src.models.rule import Rule
from src.models.transaction import Transaction
from src.schemas.anomaly import AnomalyTriageRequest

if TYPE_CHECKING:
    from sqlalchemy.orm import Session


class AnomalyService:
    """Service layer managing anomaly queries, detail retrieval, and triage."""

    @staticmethod
    def list_anomalies(
        session: Session,
        status: str | None = None,
        severity: str | None = None,
        detection_method: str | None = None,
        rule_id: uuid.UUID | None = None,
        account_id: str | None = None,
        start_date: datetime | None = None,
        end_date: datetime | None = None,
        page: int = 1,
        page_size: int = 20,
        tenant_id: str = DEFAULT_TENANT_ID,
    ) -> tuple[list[dict[str, Any]], int]:
        """Queries detected anomalies with optional filters, pagination, scoped to tenant."""
        stmt = (
            select(
                Anomaly,
                Rule.name.label("rule_name"),
                Transaction.amount.label("transaction_amount"),
            )
            .outerjoin(Rule, Anomaly.rule_id == Rule.id)
            .join(Transaction, Anomaly.transaction_id == Transaction.id)
            .where(Anomaly.tenant_id == tenant_id)
        )

        if status:
            stmt = stmt.where(Anomaly.status == status.upper())
        if severity:
            stmt = stmt.where(Anomaly.severity == severity.upper())
        if detection_method:
            stmt = stmt.where(Anomaly.detection_method == detection_method.upper())
        if rule_id:
            stmt = stmt.where(Anomaly.rule_id == rule_id)
        if account_id:
            stmt = stmt.where(Anomaly.account_id == account_id)
        if start_date:
            stmt = stmt.where(Anomaly.detected_at >= start_date)
        if end_date:
            stmt = stmt.where(Anomaly.detected_at <= end_date)

        # Count total matching records
        count_stmt = select(func.count()).select_from(stmt.subquery())
        total = session.scalar(count_stmt) or 0

        # Apply sorting and pagination
        stmt = (
            stmt.order_by(Anomaly.detected_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )

        rows = session.execute(stmt).all()
        items: list[dict[str, Any]] = []
        for anomaly, r_name, tx_amount in rows:
            items.append(
                {
                    "id": anomaly.id,
                    "transaction_id": anomaly.transaction_id,
                    "account_id": anomaly.account_id,
                    "severity": anomaly.severity,
                    "status": anomaly.status,
                    "detection_method": anomaly.detection_method,
                    "rule_id": anomaly.rule_id,
                    "rule_name": r_name,
                    "transaction_amount": tx_amount,
                    "detected_at": anomaly.detected_at,
                }
            )

        return items, total

    @staticmethod
    def get_anomaly(
        session: Session, anomaly_id: uuid.UUID, tenant_id: str | None = None
    ) -> Anomaly:
        """Retrieves an anomaly by ID with joined relations,
        raising NotFoundError if missing or wrong tenant.
        """
        anomaly = session.get(Anomaly, anomaly_id)
        if anomaly is None or (tenant_id is not None and anomaly.tenant_id != tenant_id):
            raise NotFoundError(f"Anomaly '{anomaly_id}' not found")
        return anomaly

    @staticmethod
    def triage_anomaly(
        session: Session,
        anomaly_id: uuid.UUID,
        payload: AnomalyTriageRequest,
        tenant_id: str | None = None,
    ) -> tuple[Anomaly, AnomalyFeedback]:
        """Applies reviewer triage feedback to an OPEN anomaly under a row-lock, checking tenant."""
        # Row-lock the anomaly to prevent concurrent triage race conditions
        stmt = select(Anomaly).where(Anomaly.id == anomaly_id).with_for_update()
        if tenant_id is not None:
            stmt = stmt.where(Anomaly.tenant_id == tenant_id)
        anomaly = session.scalar(stmt)
        if anomaly is None:
            raise NotFoundError(f"Anomaly '{anomaly_id}' not found")

        # Invariant: only OPEN anomalies may be triaged
        if anomaly.status != AnomalyStatus.OPEN.value:
            raise ConflictError(
                f"Anomaly '{anomaly_id}' has already been triaged as '{anomaly.status}'",
                code="ANOMALY_ALREADY_TRIAGED",
            )

        now = datetime.now(UTC)
        anomaly.status = payload.decision.value
        anomaly.updated_at = now

        feedback = AnomalyFeedback(
            anomaly_id=anomaly.id,
            decision=payload.decision.value,
            reviewer=payload.reviewer,
            notes=payload.notes,
            created_at=now,
        )
        session.add(feedback)
        session.commit()
        session.refresh(anomaly)
        session.refresh(feedback)

        return anomaly, feedback
