from __future__ import annotations

import csv
import io
import json
import time
import uuid
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from typing import TYPE_CHECKING, Any

from sqlalchemy import func, or_, select
from sqlalchemy.orm import selectinload

from src.config import get_settings
from src.core.constants import DEFAULT_TENANT_ID, AnomalyStatus
from src.core.errors import BadRequestError, ConflictError, NotFoundError
from src.models.anomaly import Anomaly
from src.models.transaction import Transaction
from src.rules.engine import RuleEngine
from src.schemas.transaction import (
    CSVUploadRowError,
    CSVUploadSummaryResponse,
    TransactionCreate,
)
from src.services.detection_pipeline import DetectionPipeline

if TYPE_CHECKING:
    from sqlalchemy.orm import Session


class TransactionService:
    """Service layer managing single, batch, and CSV transaction ingestion."""

    @staticmethod
    def create_transaction(
        session: Session,
        payload: TransactionCreate,
        rule_engine: RuleEngine | None = None,
        pipeline: DetectionPipeline | None = None,
        tenant_id: str = DEFAULT_TENANT_ID,
    ) -> tuple[Transaction, list[Anomaly]]:
        """Ingests a single transaction, evaluates multi-tier detection pipeline,
        and persists records atomically for a given tenant.
        """
        # Uniqueness check on natural transaction reference scoped to tenant
        existing = session.scalar(
            select(Transaction.id).where(
                Transaction.transaction_ref == payload.transaction_ref,
                Transaction.tenant_id == tenant_id,
            )
        )
        if existing is not None:
            raise ConflictError(
                f"Transaction reference '{payload.transaction_ref}' already exists",
                code="DUPLICATE_TRANSACTION_REF",
            )

        txn = Transaction(
            tenant_id=tenant_id,
            transaction_ref=payload.transaction_ref,
            account_id=payload.account_id,
            amount=payload.amount,
            currency=payload.currency.upper(),
            category=payload.category,
            merchant_name=payload.merchant_name,
            metadata_json=payload.metadata,
            occurred_at=payload.occurred_at,
        )

        session.add(txn)
        pipe = pipeline or DetectionPipeline(rule_engine=rule_engine)
        pipe_res = pipe.evaluate(txn, session)

        session.commit()
        session.refresh(txn)

        return txn, pipe_res.anomalies

    @staticmethod
    def create_batch(
        session: Session,
        payloads: list[TransactionCreate],
        rule_engine: RuleEngine | None = None,
        pipeline: DetectionPipeline | None = None,
        tenant_id: str = DEFAULT_TENANT_ID,
    ) -> list[tuple[Transaction, list[Anomaly]]]:
        """Ingests a JSON batch of transactions, evaluating detection rules per record."""
        settings = get_settings()
        if len(payloads) > settings.JSON_BATCH_MAX_ITEMS:
            raise BadRequestError(
                f"Batch size {len(payloads)} exceeds limit of {settings.JSON_BATCH_MAX_ITEMS}"
            )

        # Check for duplicate references within the request batch itself
        seen_refs: set[str] = set()
        for p in payloads:
            if p.transaction_ref in seen_refs:
                raise ConflictError(
                    f"Batch contains duplicate transaction_ref: '{p.transaction_ref}'",
                    code="BATCH_DUPLICATE_REF",
                )
            seen_refs.add(p.transaction_ref)

        results: list[tuple[Transaction, list[Anomaly]]] = []
        pipe = pipeline or DetectionPipeline(rule_engine=rule_engine)

        # Batch uniqueness check against database in a single query
        existing_refs = set(
            session.scalars(
                select(Transaction.transaction_ref).where(
                    Transaction.transaction_ref.in_(seen_refs),
                    Transaction.tenant_id == tenant_id,
                )
            ).all()
        )
        if existing_refs:
            first_dup = sorted(existing_refs)[0]
            raise ConflictError(
                f"Transaction reference '{first_dup}' already exists",
                code="DUPLICATE_TRANSACTION_REF",
            )

        for item in payloads:
            txn = Transaction(
                tenant_id=tenant_id,
                transaction_ref=item.transaction_ref,
                account_id=item.account_id,
                amount=item.amount,
                currency=item.currency.upper(),
                category=item.category,
                merchant_name=item.merchant_name,
                metadata_json=item.metadata,
                occurred_at=item.occurred_at,
            )

            session.add(txn)
            pipe_res = pipe.evaluate(txn, session)
            results.append((txn, pipe_res.anomalies))

        session.commit()
        return results

    @staticmethod
    def process_csv_upload(
        session: Session,
        content: str | bytes,
        rule_engine: RuleEngine | None = None,
        tenant_id: str = DEFAULT_TENANT_ID,
    ) -> CSVUploadSummaryResponse:
        """Parses CSV file content, validates rows defensively, and batches inserts."""
        start_time = time.perf_counter()
        settings = get_settings()

        text_content = content.decode("utf-8") if isinstance(content, bytes) else content
        reader = csv.DictReader(io.StringIO(text_content))
        required_cols = {
            "transaction_ref",
            "account_id",
            "amount",
            "currency",
            "category",
        }
        if reader.fieldnames is None or not required_cols.issubset(set(reader.fieldnames)):
            missing = required_cols - set(reader.fieldnames or [])
            raise BadRequestError(f"CSV missing required columns: {', '.join(sorted(missing))}")

        total_rows = 0
        successful_inserts = 0
        skipped_duplicates = 0
        failed_rows = 0
        anomalies_detected = 0
        errors: list[CSVUploadRowError] = []

        seen_refs: set[str] = set()
        engine = rule_engine or RuleEngine()
        active_rules = engine.load_active_rules(session, tenant_id=tenant_id)
        pending_records: list[tuple[Transaction, list[Anomaly]]] = []

        all_rows = list(reader)
        all_candidate_refs = [
            (r.get("transaction_ref") or "").strip()
            for r in all_rows
            if (r.get("transaction_ref") or "").strip()
        ]
        existing_db_refs: set[str] = set()
        if all_candidate_refs:
            existing_db_refs = set(
                session.scalars(
                    select(Transaction.transaction_ref).where(
                        Transaction.transaction_ref.in_(all_candidate_refs),
                        Transaction.tenant_id == tenant_id,
                    )
                ).all()
            )

        for row_idx, row in enumerate(all_rows, start=1):
            total_rows += 1
            ref = (row.get("transaction_ref") or "").strip()

            if not ref:
                failed_rows += 1
                errors.append(
                    CSVUploadRowError(
                        row=row_idx,
                        transaction_ref=None,
                        reason="transaction_ref is required",
                    )
                )
                continue

            # Duplicate check within file
            if ref in seen_refs:
                skipped_duplicates += 1
                continue

            # Duplicate check against database (O(1) in-memory batch lookup scoped to tenant)
            if ref in existing_db_refs:
                skipped_duplicates += 1
                continue

            # Validate amount
            try:
                raw_amt = row.get("amount") or "0"
                amount = Decimal(raw_amt)
                if amount <= 0:
                    failed_rows += 1
                    errors.append(
                        CSVUploadRowError(
                            row=row_idx,
                            transaction_ref=ref,
                            reason="amount must be greater than 0",
                        )
                    )
                    continue
            except InvalidOperation:
                failed_rows += 1
                errors.append(
                    CSVUploadRowError(
                        row=row_idx,
                        transaction_ref=ref,
                        reason="amount must be a valid numeric decimal",
                    )
                )
                continue

            # Validate date (defaults to current time if omitted or empty in CSV)
            raw_date = (row.get("occurred_at") or "").strip()
            if raw_date:
                try:
                    occurred_at = datetime.fromisoformat(raw_date.replace("Z", "+00:00"))
                except (ValueError, TypeError):
                    failed_rows += 1
                    errors.append(
                        CSVUploadRowError(
                            row=row_idx,
                            transaction_ref=ref,
                            reason="occurred_at must be valid ISO-8601 date",
                        )
                    )
                    continue
            else:
                occurred_at = datetime.now(timezone.utc)

            # Parse optional metadata
            raw_meta = row.get("metadata")
            metadata: dict[str, Any] = {}
            if raw_meta:
                try:
                    metadata = json.loads(raw_meta)
                except Exception:
                    metadata = {}

            seen_refs.add(ref)

            txn = Transaction(
                tenant_id=tenant_id,
                transaction_ref=ref,
                account_id=row.get("account_id", "").strip(),
                amount=amount,
                currency=(row.get("currency") or "USD").strip().upper(),
                category=row.get("category", "").strip(),
                merchant_name=row.get("merchant_name") or None,
                metadata_json=metadata,
                occurred_at=occurred_at,
            )

            # Evaluate rules
            eval_results = engine.evaluate_transaction(txn, session, rules=active_rules)
            anomalies: list[Anomaly] = []
            for r in eval_results:
                anom = Anomaly(
                    tenant_id=tenant_id,
                    transaction_id=txn.id,
                    rule_id=r.rule_id,
                    account_id=txn.account_id,
                    severity=r.severity,
                    detection_method=r.detection_method,
                    status=AnomalyStatus.OPEN.value,
                    details=r.details,
                )
                anomalies.append(anom)
                txn.anomalies.append(anom)

            anomalies_detected += len(anomalies)
            pending_records.append((txn, anomalies))
            successful_inserts += 1

            # Commit in chunks per configuration
            if len(pending_records) >= settings.CSV_BATCH_CHUNK_SIZE:
                for t, _ in pending_records:
                    session.add(t)
                session.commit()
                pending_records.clear()

        # Flush remaining pending records
        if pending_records:
            for t, _ in pending_records:
                session.add(t)
            session.commit()
            pending_records.clear()

        duration_ms = round((time.perf_counter() - start_time) * 1000, 2)

        return CSVUploadSummaryResponse(
            total_rows_processed=total_rows,
            successful_inserts=successful_inserts,
            skipped_duplicates=skipped_duplicates,
            failed_rows=failed_rows,
            anomalies_detected=anomalies_detected,
            processing_time_ms=duration_ms,
            errors=errors,
        )

    @staticmethod
    def list_transactions(
        session: Session,
        tenant_id: str = DEFAULT_TENANT_ID,
        account_id: str | None = None,
        category: str | None = None,
        search: str | None = None,
        date_from: datetime | None = None,
        date_to: datetime | None = None,
        min_amount: Decimal | None = None,
        max_amount: Decimal | None = None,
        currency: str | None = None,
        sort_by: str = "occurred_at",
        sort_order: str = "desc",
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[dict[str, Any]], int]:
        """Queries transactions with filtering, sorting, and pagination scoped to tenant."""
        stmt = (
            select(
                Transaction,
                func.count(Anomaly.id).label("anomaly_count"),
            )
            .outerjoin(Anomaly, Transaction.id == Anomaly.transaction_id)
            .where(Transaction.tenant_id == tenant_id)
            .group_by(Transaction.id)
        )

        if account_id:
            stmt = stmt.where(Transaction.account_id == account_id)
        if category:
            cat_normalized = category.replace("_", " ").lower()
            stmt = stmt.where(
                or_(
                    func.lower(Transaction.category).contains(cat_normalized),
                    func.lower(Transaction.category).contains(category.lower()),
                )
            )
        if search:
            s_pattern = f"%{search}%"
            stmt = stmt.where(
                or_(
                    Transaction.account_id.ilike(s_pattern),
                    Transaction.transaction_ref.ilike(s_pattern),
                    Transaction.merchant_name.ilike(s_pattern),
                    Transaction.category.ilike(s_pattern),
                )
            )
        if date_from:
            stmt = stmt.where(Transaction.occurred_at >= date_from)
        if date_to:
            stmt = stmt.where(Transaction.occurred_at <= date_to)
        if min_amount is not None:
            stmt = stmt.where(Transaction.amount >= min_amount)
        if max_amount is not None:
            stmt = stmt.where(Transaction.amount <= max_amount)
        if currency:
            stmt = stmt.where(Transaction.currency == currency.upper())

        # Count total matching rows scoped to tenant
        count_stmt = select(func.count(Transaction.id)).where(Transaction.tenant_id == tenant_id)
        if account_id:
            count_stmt = count_stmt.where(Transaction.account_id == account_id)
        if category:
            cat_normalized = category.replace("_", " ").lower()
            count_stmt = count_stmt.where(
                or_(
                    func.lower(Transaction.category).contains(cat_normalized),
                    func.lower(Transaction.category).contains(category.lower()),
                )
            )
        if search:
            s_pattern = f"%{search}%"
            count_stmt = count_stmt.where(
                or_(
                    Transaction.account_id.ilike(s_pattern),
                    Transaction.transaction_ref.ilike(s_pattern),
                    Transaction.merchant_name.ilike(s_pattern),
                    Transaction.category.ilike(s_pattern),
                )
            )
        if date_from:
            count_stmt = count_stmt.where(Transaction.occurred_at >= date_from)
        if date_to:
            count_stmt = count_stmt.where(Transaction.occurred_at <= date_to)
        if min_amount is not None:
            count_stmt = count_stmt.where(Transaction.amount >= min_amount)
        if max_amount is not None:
            count_stmt = count_stmt.where(Transaction.amount <= max_amount)
        if currency:
            count_stmt = count_stmt.where(Transaction.currency == currency.upper())

        total = session.scalar(count_stmt) or 0

        # Sorting
        sort_col = Transaction.amount if sort_by == "amount" else Transaction.occurred_at
        if sort_order.lower() == "asc":
            stmt = stmt.order_by(sort_col.asc())
        else:
            stmt = stmt.order_by(sort_col.desc())

        stmt = stmt.offset((page - 1) * page_size).limit(page_size)

        rows = session.execute(stmt).all()
        items: list[dict[str, Any]] = []
        for txn, anom_cnt in rows:
            items.append(
                {
                    "id": txn.id,
                    "transaction_ref": txn.transaction_ref,
                    "account_id": txn.account_id,
                    "amount": txn.amount,
                    "currency": txn.currency,
                    "category": txn.category,
                    "occurred_at": txn.occurred_at,
                    "anomaly_count": anom_cnt,
                }
            )

        return items, total

    @staticmethod
    def get_transaction(
        session: Session,
        transaction_id: uuid.UUID,
        tenant_id: str | None = None,
    ) -> Transaction:
        """Retrieves transaction by ID, raising NotFoundError if missing or tenant mismatch."""
        stmt = (
            select(Transaction)
            .options(
                selectinload(Transaction.features),
                selectinload(Transaction.anomalies).selectinload(Anomaly.rule),
                selectinload(Transaction.anomalies).selectinload(Anomaly.explanation),
            )
            .where(Transaction.id == transaction_id)
        )
        if tenant_id is not None:
            stmt = stmt.where(Transaction.tenant_id == tenant_id)

        txn = session.execute(stmt).scalars().first()
        if txn is None:
            raise NotFoundError(f"Transaction '{transaction_id}' not found")

        # Automatically derive and persist behavioral feature vector if not yet saved
        if txn.features is None:
            try:
                from src.ml.features import FeatureExtractor
                feat = FeatureExtractor.extract(txn, session)
                FeatureExtractor.persist_features(txn, feat, session)
                session.commit()
                session.refresh(txn)
            except Exception:
                session.rollback()

        return txn
