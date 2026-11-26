from __future__ import annotations

import csv
import io
import uuid
from collections.abc import Generator
from datetime import datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from src.core.constants import DEFAULT_TENANT_ID, FeedbackDecision
from src.models.anomaly import Anomaly
from src.models.feedback import AnomalyFeedback
from src.models.rule import Rule
from src.models.transaction import Transaction

if TYPE_CHECKING:
    pass


class ExportService:
    """Service providing streaming CSV/JSON export generators for compliance and auditing."""

    @staticmethod
    def stream_anomalies_csv(
        session: Session,
        tenant_id: str = DEFAULT_TENANT_ID,
        status: str | None = None,
        severity: str | None = None,
        rule_id: str | None = None,
        account_id: str | None = None,
        start_date: datetime | None = None,
        end_date: datetime | None = None,
        batch_size: int = 200,
    ) -> Generator[str, None, None]:
        """Memory-efficient streaming generator yielding CSV chunks for anomalous transactions."""
        output = io.StringIO()
        writer = csv.writer(output)

        # Header row
        headers = [
            "anomaly_id",
            "transaction_id",
            "transaction_ref",
            "account_id",
            "amount",
            "currency",
            "severity",
            "detection_method",
            "rule_name",
            "status",
            "human_decision",
            "triage_notes",
            "triaged_at",
            "detected_at",
        ]
        writer.writerow(headers)
        yield output.getvalue()
        output.seek(0)
        output.truncate(0)

        stmt = (
            select(
                Anomaly,
                Transaction.transaction_ref,
                Transaction.account_id,
                Transaction.amount,
                Transaction.currency,
                Rule.name.label("rule_name"),
                AnomalyFeedback.decision.label("human_decision"),
                AnomalyFeedback.notes.label("triage_notes"),
                AnomalyFeedback.created_at.label("triaged_at"),
            )
            .join(Transaction, Anomaly.transaction_id == Transaction.id)
            .outerjoin(Rule, Anomaly.rule_id == Rule.id)
            .outerjoin(AnomalyFeedback, Anomaly.id == AnomalyFeedback.anomaly_id)
            .where(Anomaly.tenant_id == tenant_id)
        )

        if status:
            stmt = stmt.where(Anomaly.status == status)
        if severity:
            stmt = stmt.where(Anomaly.severity == severity)
        if rule_id:
            try:
                rule_uuid = (
                    uuid.UUID(str(rule_id)) if not isinstance(rule_id, uuid.UUID) else rule_id
                )
                stmt = stmt.where(Anomaly.rule_id == rule_uuid)
            except (ValueError, AttributeError):
                stmt = stmt.where(Anomaly.rule_id == rule_id)
        if account_id:
            stmt = stmt.where(Transaction.account_id == account_id)
        if start_date:
            stmt = stmt.where(Anomaly.detected_at >= start_date)
        if end_date:
            stmt = stmt.where(Anomaly.detected_at <= end_date)

        stmt = stmt.order_by(Anomaly.detected_at.desc()).execution_options(yield_per=batch_size)

        for row in session.execute(stmt):
            anomaly = row[0]
            writer.writerow(
                [
                    str(anomaly.id),
                    str(anomaly.transaction_id),
                    row.transaction_ref or "",
                    row.account_id or "",
                    f"{row.amount:.2f}" if row.amount is not None else "",
                    row.currency or "",
                    anomaly.severity,
                    anomaly.detection_method,
                    row.rule_name or "",
                    anomaly.status,
                    row.human_decision or "",
                    row.triage_notes or "",
                    row.triaged_at.isoformat() if row.triaged_at else "",
                    anomaly.detected_at.isoformat() if anomaly.detected_at else "",
                ]
            )
            yield output.getvalue()
            output.seek(0)
            output.truncate(0)

    @staticmethod
    def stream_transactions_csv(
        session: Session,
        tenant_id: str = DEFAULT_TENANT_ID,
        account_id: str | None = None,
        category: str | None = None,
        start_date: datetime | None = None,
        end_date: datetime | None = None,
        batch_size: int = 500,
    ) -> Generator[str, None, None]:
        """Memory-efficient streaming generator yielding CSV chunks for transactions."""
        output = io.StringIO()
        writer = csv.writer(output)

        headers = [
            "transaction_id",
            "transaction_ref",
            "account_id",
            "amount",
            "currency",
            "category",
            "merchant_name",
            "occurred_at",
            "created_at",
        ]
        writer.writerow(headers)
        yield output.getvalue()
        output.seek(0)
        output.truncate(0)

        stmt = select(Transaction).where(Transaction.tenant_id == tenant_id)

        if account_id:
            stmt = stmt.where(Transaction.account_id == account_id)
        if category:
            stmt = stmt.where(Transaction.category == category)
        if start_date:
            stmt = stmt.where(Transaction.occurred_at >= start_date)
        if end_date:
            stmt = stmt.where(Transaction.occurred_at <= end_date)

        stmt = stmt.order_by(Transaction.occurred_at.desc()).execution_options(yield_per=batch_size)

        for txn in session.scalars(stmt):
            writer.writerow(
                [
                    str(txn.id),
                    txn.transaction_ref,
                    txn.account_id,
                    f"{txn.amount:.2f}",
                    txn.currency,
                    txn.category or "",
                    txn.merchant_name or "",
                    txn.occurred_at.isoformat() if txn.occurred_at else "",
                    txn.created_at.isoformat() if txn.created_at else "",
                ]
            )
            yield output.getvalue()
            output.seek(0)
            output.truncate(0)

    @staticmethod
    def generate_precision_report(
        session: Session,
        tenant_id: str = DEFAULT_TENANT_ID,
    ) -> dict[str, Any]:
        """Calculates system-wide and rule-by-rule precision statistics based on human triage."""
        rules_stmt = select(Rule).where(Rule.tenant_id == tenant_id).order_by(Rule.name.asc())
        rules = list(session.scalars(rules_stmt).all())

        rule_breakdowns = []
        total_system_anomalies = 0
        total_system_confirmed = 0
        total_system_dismissed = 0

        for r in rules:
            # Query triage counts for this rule within tenant
            stmt = (
                select(
                    func.count(Anomaly.id).label("total_anomalies"),
                    func.count(AnomalyFeedback.id)
                    .filter(AnomalyFeedback.decision == FeedbackDecision.CONFIRMED.value)
                    .label("confirmed_count"),
                    func.count(AnomalyFeedback.id)
                    .filter(AnomalyFeedback.decision == FeedbackDecision.DISMISSED.value)
                    .label("dismissed_count"),
                )
                .outerjoin(AnomalyFeedback, Anomaly.id == AnomalyFeedback.anomaly_id)
                .where(Anomaly.rule_id == r.id, Anomaly.tenant_id == tenant_id)
            )
            row = session.execute(stmt).one()
            total_anom = row.total_anomalies or 0
            conf = row.confirmed_count or 0
            dism = row.dismissed_count or 0
            triaged = conf + dism
            pending = max(0, total_anom - triaged)
            precision = round(conf / triaged, 4) if triaged > 0 else 0.0

            total_system_anomalies += total_anom
            total_system_confirmed += conf
            total_system_dismissed += dism

            rule_breakdowns.append(
                {
                    "rule_id": str(r.id),
                    "rule_name": r.name,
                    "rule_type": r.rule_type,
                    "total_anomalies": total_anom,
                    "confirmed_count": conf,
                    "dismissed_count": dism,
                    "pending_count": pending,
                    "precision_score": precision,
                }
            )

        system_triaged = total_system_confirmed + total_system_dismissed
        system_precision = (
            round(total_system_confirmed / system_triaged, 4) if system_triaged > 0 else 0.0
        )

        return {
            "tenant_id": tenant_id,
            "generated_at": datetime.now().isoformat(),
            "summary": {
                "total_anomalies": total_system_anomalies,
                "total_confirmed": total_system_confirmed,
                "total_dismissed": total_system_dismissed,
                "total_pending": max(0, total_system_anomalies - system_triaged),
                "overall_precision": system_precision,
            },
            "rules": rule_breakdowns,
        }

    @staticmethod
    def stream_precision_report_csv(
        report_data: dict[str, Any],
    ) -> Generator[str, None, None]:
        """Streams CSV format for precision report."""
        output = io.StringIO()
        writer = csv.writer(output)

        headers = [
            "rule_id",
            "rule_name",
            "rule_type",
            "total_anomalies",
            "confirmed_count",
            "dismissed_count",
            "pending_count",
            "precision_score",
        ]
        writer.writerow(headers)
        yield output.getvalue()
        output.seek(0)
        output.truncate(0)

        for item in report_data.get("rules", []):
            writer.writerow(
                [
                    item["rule_id"],
                    item["rule_name"],
                    item["rule_type"],
                    item["total_anomalies"],
                    item["confirmed_count"],
                    item["dismissed_count"],
                    item["pending_count"],
                    f"{item['precision_score']:.4f}",
                ]
            )
            yield output.getvalue()
            output.seek(0)
            output.truncate(0)
