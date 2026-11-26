from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import TYPE_CHECKING

from sqlalchemy import func, select

from src.core.constants import DEFAULT_TENANT_ID, AnomalyStatus, RuleType
from src.core.errors import BadRequestError, ConflictError, NotFoundError
from src.models.anomaly import Anomaly
from src.models.rule import Rule
from src.schemas.rule import RuleCreate, RuleStatsResponse

if TYPE_CHECKING:
    from sqlalchemy.orm import Session


class RuleService:
    """Service layer managing rule lifecycle, parameter validation, and effectiveness analytics."""

    @staticmethod
    def list_rules(
        session: Session,
        tenant_id: str = DEFAULT_TENANT_ID,
        rule_type: str | None = None,
        is_active: bool | None = None,
    ) -> list[Rule]:
        """Retrieves all detection rules ordered by creation timestamp, scoped to tenant."""
        stmt = select(Rule).where(Rule.tenant_id == tenant_id)
        if rule_type:
            stmt = stmt.where(Rule.rule_type == rule_type.upper())
        if is_active is not None:
            stmt = stmt.where(Rule.is_active == is_active)
        stmt = stmt.order_by(Rule.created_at.asc())
        return list(session.scalars(stmt).all())

    @staticmethod
    def get_rule(session: Session, rule_id: uuid.UUID, tenant_id: str | None = None) -> Rule:
        """Retrieves a single rule by ID or raises NotFoundError, verifying tenant ownership."""
        rule = session.get(Rule, rule_id)
        if rule is None or (tenant_id is not None and rule.tenant_id != tenant_id):
            raise NotFoundError(f"Rule '{rule_id}' not found")
        return rule

    @staticmethod
    def create_rule(
        session: Session, payload: RuleCreate, tenant_id: str = DEFAULT_TENANT_ID
    ) -> Rule:
        """Registers a new detection rule, validating parameters per rule_type for the tenant."""
        # Uniqueness check on rule name scoped to tenant
        existing = session.scalar(
            select(Rule).where(Rule.name == payload.name, Rule.tenant_id == tenant_id)
        )
        if existing is not None:
            raise ConflictError(
                f"Rule with name '{payload.name}' already exists",
                code="RULE_NAME_CONFLICT",
            )

        # Parameter validation per rule type
        params = payload.parameters
        if payload.rule_type == RuleType.THRESHOLD:
            if "max_amount" not in params:
                raise BadRequestError("Threshold rule requires 'max_amount' in parameters")
            try:
                val = float(params["max_amount"])
                if val <= 0:
                    raise ValueError
            except (TypeError, ValueError):
                raise BadRequestError(
                    "'max_amount' in threshold parameters must be a positive number"
                ) from None

        elif payload.rule_type == RuleType.DUPLICATE:
            if "window_minutes" in params:
                try:
                    win = int(params["window_minutes"])
                    if win <= 0:
                        raise ValueError
                except (TypeError, ValueError):
                    raise BadRequestError(
                        "'window_minutes' in duplicate parameters must be a positive integer"
                    ) from None

        elif payload.rule_type == RuleType.FREQUENCY:
            if "window_minutes" in params:
                try:
                    win = int(params["window_minutes"])
                    if win <= 0:
                        raise ValueError
                except (TypeError, ValueError):
                    raise BadRequestError(
                        "'window_minutes' in frequency parameters must be a positive integer"
                    ) from None
            if "max_count" in params:
                try:
                    cnt = int(params["max_count"])
                    if cnt <= 0:
                        raise ValueError
                except (TypeError, ValueError):
                    raise BadRequestError(
                        "'max_count' in frequency parameters must be a positive integer"
                    ) from None

        elif payload.rule_type == RuleType.STATISTICAL:
            if "threshold" in params:
                try:
                    thresh = float(params["threshold"])
                    if thresh <= 0:
                        raise ValueError
                except (TypeError, ValueError):
                    raise BadRequestError(
                        "'threshold' in statistical parameters must be a positive number"
                    ) from None
            if "min_samples" in params:
                try:
                    samples = int(params["min_samples"])
                    if samples < 2:
                        raise ValueError
                except (TypeError, ValueError):
                    raise BadRequestError(
                        "'min_samples' in statistical parameters must be an integer >= 2"
                    ) from None
            if "window_days" in params and params["window_days"] is not None:
                try:
                    win_days = int(params["window_days"])
                    if win_days <= 0:
                        raise ValueError
                except (TypeError, ValueError):
                    raise BadRequestError(
                        "'window_days' in statistical parameters must be a positive integer"
                    ) from None
            if "category_specific" in params and not isinstance(params["category_specific"], bool):
                raise BadRequestError(
                    "'category_specific' in statistical parameters must be a boolean"
                )

        rule = Rule(
            tenant_id=tenant_id,
            name=payload.name,
            description=payload.description,
            rule_type=payload.rule_type.value,
            severity=payload.severity.value,
            parameters=payload.parameters,
            is_active=payload.is_active,
        )
        session.add(rule)
        session.commit()
        session.refresh(rule)
        return rule

    @staticmethod
    def set_rule_status(
        session: Session, rule_id: uuid.UUID, is_active: bool, tenant_id: str | None = None
    ) -> Rule:
        """Activates or deactivates a rule."""
        rule = RuleService.get_rule(session, rule_id, tenant_id=tenant_id)
        rule.is_active = is_active
        rule.updated_at = datetime.now(UTC)
        session.commit()
        session.refresh(rule)
        return rule

    @staticmethod
    def delete_rule(session: Session, rule_id: uuid.UUID, tenant_id: str | None = None) -> None:
        """Deletes a rule by ID."""
        rule = RuleService.get_rule(session, rule_id, tenant_id=tenant_id)
        session.delete(rule)
        session.commit()

    @staticmethod
    def get_rule_stats(
        session: Session, rule_id: uuid.UUID, tenant_id: str | None = None
    ) -> RuleStatsResponse:
        """Calculates precision rate and status breakdown for a given rule."""
        rule = RuleService.get_rule(session, rule_id, tenant_id=tenant_id)

        total_triggered = (
            session.scalar(select(func.count(Anomaly.id)).where(Anomaly.rule_id == rule_id)) or 0
        )

        confirmed_count = (
            session.scalar(
                select(func.count(Anomaly.id)).where(
                    Anomaly.rule_id == rule_id,
                    Anomaly.status == AnomalyStatus.CONFIRMED.value,
                )
            )
            or 0
        )

        dismissed_count = (
            session.scalar(
                select(func.count(Anomaly.id)).where(
                    Anomaly.rule_id == rule_id,
                    Anomaly.status == AnomalyStatus.DISMISSED.value,
                )
            )
            or 0
        )

        open_count = (
            session.scalar(
                select(func.count(Anomaly.id)).where(
                    Anomaly.rule_id == rule_id,
                    Anomaly.status == AnomalyStatus.OPEN.value,
                )
            )
            or 0
        )

        evaluated_total = confirmed_count + dismissed_count
        precision_rate = round(confirmed_count / evaluated_total, 4) if evaluated_total > 0 else 0.0

        return RuleStatsResponse(
            rule_id=rule.id,
            rule_name=rule.name,
            total_triggered=total_triggered,
            confirmed_count=confirmed_count,
            dismissed_count=dismissed_count,
            open_count=open_count,
            precision_rate=precision_rate,
        )
