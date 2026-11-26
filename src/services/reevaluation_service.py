from __future__ import annotations

import time
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import and_, select
from sqlalchemy.orm import Session, selectinload

from src.core.constants import DEFAULT_TENANT_ID, DetectionMethod
from src.core.errors import BadRequestError, NotFoundError
from src.core.logging import get_logger
from src.models.anomaly import Anomaly
from src.models.contract import Contract
from src.models.rule import Rule
from src.models.transaction import Transaction
from src.rules.contract import evaluate_contracts_for_transaction
from src.rules.engine import RuleEngine
from src.schemas.reevaluation import (
    BatchReevaluationRequest,
    BatchReevaluationResponse,
    SingleRuleReevaluationRequest,
)

logger = get_logger(__name__)


class ReevaluationService:
    """Retroactive batch re-evaluation of rules/contracts across historical data (FR-802)."""

    def __init__(self, rule_engine: RuleEngine | None = None) -> None:
        self.rule_engine = rule_engine or RuleEngine(fail_open=True)

    def reevaluate_batch(
        self,
        session: Session,
        request: BatchReevaluationRequest,
        tenant_id: str = DEFAULT_TENANT_ID,
    ) -> BatchReevaluationResponse:
        """Evaluates historical transactions across rules/contracts scoped to tenant."""
        start_time = time.perf_counter()

        # 1. Resolve date window
        date_to = request.date_to or datetime.now(UTC)
        if request.date_from is not None:
            date_from = request.date_from
        elif request.lookback_days is not None:
            date_from = date_to - timedelta(days=request.lookback_days)
        else:
            # Default to 30 days lookback if unspecified
            date_from = date_to - timedelta(days=30)

        # 2. Resolve target rules to evaluate (scoped to tenant)
        target_rules: list[Rule] = []
        rule_stmt = select(Rule).where(Rule.is_active.is_(True), Rule.tenant_id == tenant_id)
        if request.rule_ids:
            rule_stmt = rule_stmt.where(Rule.id.in_(request.rule_ids))
            target_rules = list(session.scalars(rule_stmt).all())
        elif request.rule_ids is None and request.contract_ids is None:
            # If neither rule_ids nor contract_ids specified, run all active rules for this tenant
            target_rules = list(session.scalars(rule_stmt).all())
        elif request.rule_ids is None and request.contract_ids:
            # Explicitly only contract_ids requested, do not evaluate rules
            target_rules = []

        # 3. Resolve target contracts to evaluate (scoped to tenant)
        target_contracts: list[Contract] = []
        evaluate_contracts = False
        if request.contract_ids:
            evaluate_contracts = True
            contract_stmt = (
                select(Contract)
                .where(
                    Contract.id.in_(request.contract_ids),
                    Contract.is_active.is_(True),
                    Contract.tenant_id == tenant_id,
                )
                .options(selectinload(Contract.clauses))
            )
            target_contracts = list(session.scalars(contract_stmt).all())
        elif request.contract_ids is None and request.rule_ids is None:
            # If neither specified, evaluate all active contracts for this tenant
            evaluate_contracts = True
            contract_stmt = (
                select(Contract)
                .where(Contract.is_active.is_(True), Contract.tenant_id == tenant_id)
                .options(selectinload(Contract.clauses))
            )
            target_contracts = list(session.scalars(contract_stmt).all())

        # 4. Fetch historical transactions within window ordered chronologically (tenant scoped)
        tx_stmt = (
            select(Transaction)
            .where(
                and_(
                    Transaction.tenant_id == tenant_id,
                    Transaction.occurred_at >= date_from,
                    Transaction.occurred_at <= date_to,
                )
            )
            .order_by(Transaction.occurred_at.asc())
            .limit(request.limit)
        )
        transactions = list(session.scalars(tx_stmt).all())
        transactions_scanned = len(transactions)

        if not transactions:
            duration_ms = round((time.perf_counter() - start_time) * 1000, 2)
            return BatchReevaluationResponse(
                transactions_scanned=0,
                anomalies_flagged=0,
                anomalies_persisted=0,
                duplicates_skipped=0,
                dry_run=request.dry_run,
                duration_ms=duration_ms,
                new_anomaly_ids=[],
                rule_ids_evaluated=[r.id for r in target_rules],
            )

        # 5. Fetch existing anomalies for deduplication (FR-802 AC)
        tx_ids = [t.id for t in transactions]
        existing_stmt = select(
            Anomaly.transaction_id,
            Anomaly.rule_id,
            Anomaly.detection_method,
            Anomaly.details,
        ).where(Anomaly.transaction_id.in_(tx_ids), Anomaly.tenant_id == tenant_id)

        existing_records = session.execute(existing_stmt).all()

        existing_rule_keys: set[tuple[uuid.UUID, uuid.UUID | None]] = {
            (rec.transaction_id, rec.rule_id) for rec in existing_records if rec.rule_id is not None
        }

        existing_contract_keys: set[tuple[uuid.UUID, str, str]] = set()
        for rec in existing_records:
            if rec.detection_method == DetectionMethod.CONTRACT.value and rec.details:
                d = dict(rec.details)
                clause_type = str(d.get("clause_type", ""))
                contract_name = str(d.get("contract_name", ""))
                existing_contract_keys.add((rec.transaction_id, clause_type, contract_name))

        # 6. Execute evaluations
        anomalies_flagged = 0
        duplicates_skipped = 0
        new_anomalies: list[Anomaly] = []

        for tx in transactions:
            # Evaluate against target rules
            if target_rules:
                rule_results = self.rule_engine.evaluate_transaction(
                    tx, session, rules=target_rules
                )
                for r_res in rule_results:
                    anomalies_flagged += 1
                    dedup_key = (tx.id, r_res.rule_id)
                    if dedup_key in existing_rule_keys:
                        duplicates_skipped += 1
                    else:
                        new_anomaly = Anomaly(
                            tenant_id=tenant_id,
                            transaction_id=tx.id,
                            rule_id=r_res.rule_id,
                            account_id=tx.account_id,
                            severity=r_res.severity,
                            detection_method=DetectionMethod.RULE.value,
                            status="OPEN",
                            details=r_res.details,
                        )
                        existing_rule_keys.add(dedup_key)
                        new_anomalies.append(new_anomaly)

            # Evaluate against target contracts if applicable
            if evaluate_contracts and target_contracts:
                c_results = self._evaluate_contracts_for_tx(tx, session, target_contracts)
                for c_res in c_results:
                    anomalies_flagged += 1
                    c_details = dict(c_res.details) if c_res.details else {}
                    c_key = (
                        tx.id,
                        str(c_details.get("clause_type", "")),
                        str(c_details.get("contract_name", "")),
                    )
                    if c_key in existing_contract_keys:
                        duplicates_skipped += 1
                    else:
                        new_anomaly = Anomaly(
                            tenant_id=tenant_id,
                            transaction_id=tx.id,
                            rule_id=None,
                            account_id=tx.account_id,
                            severity=c_res.severity,
                            detection_method=DetectionMethod.CONTRACT.value,
                            status="OPEN",
                            details=c_res.details,
                        )
                        existing_contract_keys.add(c_key)
                        new_anomalies.append(new_anomaly)

        # 7. Persist newly detected anomalies if not dry_run
        new_anomaly_ids: list[uuid.UUID] = []
        if not request.dry_run and new_anomalies:
            session.add_all(new_anomalies)
            session.flush()
            new_anomaly_ids = [a.id for a in new_anomalies]
            session.commit()

        duration_ms = round((time.perf_counter() - start_time) * 1000, 2)

        logger.info(
            "batch_reevaluation_completed",
            tenant_id=tenant_id,
            transactions_scanned=transactions_scanned,
            anomalies_flagged=anomalies_flagged,
            anomalies_persisted=len(new_anomaly_ids),
            duplicates_skipped=duplicates_skipped,
            dry_run=request.dry_run,
            duration_ms=duration_ms,
        )

        return BatchReevaluationResponse(
            transactions_scanned=transactions_scanned,
            anomalies_flagged=anomalies_flagged,
            anomalies_persisted=len(new_anomaly_ids),
            duplicates_skipped=duplicates_skipped,
            dry_run=request.dry_run,
            duration_ms=duration_ms,
            new_anomaly_ids=new_anomaly_ids,
            rule_ids_evaluated=[r.id for r in target_rules],
        )

    def reevaluate_single_rule(
        self,
        session: Session,
        rule_id: uuid.UUID,
        request: SingleRuleReevaluationRequest,
        tenant_id: str = DEFAULT_TENANT_ID,
    ) -> BatchReevaluationResponse:
        """Re-evaluates a single specific rule retroactively scoped to tenant."""
        rule = session.get(Rule, rule_id)
        if rule is None or rule.tenant_id != tenant_id:
            raise NotFoundError(f"Rule with ID '{rule_id}' not found", code="RULE_NOT_FOUND")

        if not rule.is_active:
            msg = f"Rule '{rule.name}' ({rule_id}) is inactive. Activate rule before re-evaluating."
            raise BadRequestError(msg, code="RULE_INACTIVE")

        batch_req = BatchReevaluationRequest(
            rule_ids=[rule_id],
            contract_ids=[],
            lookback_days=request.lookback_days,
            dry_run=request.dry_run,
            limit=request.limit,
        )
        return self.reevaluate_batch(session, batch_req, tenant_id=tenant_id)

    def reevaluate_single_contract(
        self,
        session: Session,
        contract_id: uuid.UUID,
        request: SingleRuleReevaluationRequest,
        tenant_id: str = DEFAULT_TENANT_ID,
    ) -> BatchReevaluationResponse:
        """Re-evaluates a single specific contract retroactively scoped to tenant."""
        contract = session.get(Contract, contract_id)
        if contract is None or contract.tenant_id != tenant_id:
            raise NotFoundError(
                f"Contract with ID '{contract_id}' not found",
                code="CONTRACT_NOT_FOUND",
            )

        if not contract.is_active:
            msg = (
                f"Contract '{contract.name}' ({contract_id}) is inactive. "
                "Activate before re-evaluating."
            )
            raise BadRequestError(msg, code="CONTRACT_INACTIVE")

        batch_req = BatchReevaluationRequest(
            rule_ids=[],
            contract_ids=[contract_id],
            lookback_days=request.lookback_days,
            dry_run=request.dry_run,
            limit=request.limit,
        )
        return self.reevaluate_batch(session, batch_req, tenant_id=tenant_id)

    def _evaluate_contracts_for_tx(
        self,
        transaction: Transaction,
        session: Session,
        target_contracts: list[Contract],
    ) -> list[Any]:
        """Helper to evaluate transaction against a specific set of candidate contracts."""
        return evaluate_contracts_for_transaction(
            transaction=transaction,
            session=session,
            contracts=target_contracts,
        )
