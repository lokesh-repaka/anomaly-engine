from __future__ import annotations

import time
import uuid
from typing import TYPE_CHECKING

from sqlalchemy import desc, select
from sqlalchemy.orm import Session, sessionmaker

from src.core.errors import NotFoundError
from src.core.llm import get_llm_client
from src.core.llm.base import BaseLLMClient, LLMExplanationResult
from src.core.llm.prompts import format_anomaly_prompt
from src.core.logging import get_logger
from src.database import SessionLocal
from src.models.anomaly import Anomaly
from src.models.explanation import AnomalyExplanation
from src.services.explanation_cache import (
    calculate_token_cost,
    compute_anomaly_cache_key,
    explanation_cache,
)

if TYPE_CHECKING:
    pass

logger = get_logger(__name__)


class ExplanationService:
    """Service orchestrating LLM anomaly explanations, two-tier caching, and token cost tracking."""

    @staticmethod
    async def get_or_generate_explanation(
        session: Session,
        anomaly_id: uuid.UUID,
        force_regenerate: bool = False,
        llm_client: BaseLLMClient | None = None,
        tenant_id: str | None = None,
    ) -> tuple[AnomalyExplanation, bool]:
        """Retrieves an existing explanation or invokes the configured LLM client.

        Returns:
            tuple[AnomalyExplanation, bool]: The persisted explanation record and a boolean
            indicating whether it was served from cache (`cached=True`).
        """
        # Fetch anomaly with related transaction and rule
        anomaly = session.scalar(select(Anomaly).where(Anomaly.id == anomaly_id))
        if anomaly is None or (tenant_id is not None and anomaly.tenant_id != tenant_id):
            raise NotFoundError(
                f"Anomaly with ID '{anomaly_id}' was not found",
                code="ANOMALY_NOT_FOUND",
            )

        # 1. Direct Anomaly Cache: Return existing if already generated
        if anomaly.explanation is not None and not force_regenerate:
            logger.info(
                "explanation_served_from_direct_cache",
                anomaly_id=str(anomaly.id),
                explanation_id=str(anomaly.explanation.id),
                provider=anomaly.explanation.provider,
            )
            return anomaly.explanation, True

        # Compute deterministic pattern cache key
        cache_key = compute_anomaly_cache_key(anomaly, anomaly.transaction)

        if not force_regenerate:
            # 2. In-Memory LRU Cache: Check if pattern was recently generated in memory
            lru_result = explanation_cache.get(cache_key)
            if lru_result is not None:
                logger.info(
                    "explanation_served_from_lru_cache",
                    anomaly_id=str(anomaly.id),
                    cache_key=cache_key,
                )
                exp = ExplanationService._persist_or_update_explanation(
                    session=session,
                    anomaly=anomaly,
                    cache_key=cache_key,
                    result=lru_result,
                    duration_ms=0.0,
                )
                return exp, True

            # 3. Relational Pattern Cache: Check if identical signature was persisted in DB
            db_cached = session.scalars(
                select(AnomalyExplanation)
                .where(AnomalyExplanation.cache_key == cache_key)
                .order_by(desc(AnomalyExplanation.created_at))
                .limit(1)
            ).first()

            if db_cached is not None:
                logger.info(
                    "explanation_served_from_pattern_db_cache",
                    anomaly_id=str(anomaly.id),
                    source_explanation_id=str(db_cached.id),
                    cache_key=cache_key,
                )
                cached_result = LLMExplanationResult(
                    explanation_text=db_cached.explanation_text,
                    risk_assessment=db_cached.risk_assessment,
                    recommended_action=db_cached.recommended_action,
                    provider=db_cached.provider,
                    model=db_cached.model,
                    prompt_tokens=db_cached.prompt_tokens,
                    completion_tokens=db_cached.completion_tokens,
                )
                explanation_cache.set(cache_key, cached_result)
                exp = ExplanationService._persist_or_update_explanation(
                    session=session,
                    anomaly=anomaly,
                    cache_key=cache_key,
                    result=cached_result,
                    duration_ms=0.0,
                )
                return exp, True

        # 4. Cache Miss or force_regenerate=True: Invoke LLM
        client = llm_client or get_llm_client()

        # Build prompt from multi-tier anomaly context
        anomaly_dict = {
            "id": str(anomaly.id),
            "detection_method": anomaly.detection_method,
            "severity": anomaly.severity,
            "details": anomaly.details,
            "rule_name": anomaly.rule_name,
        }
        transaction_dict = {
            "reference": anomaly.transaction.transaction_ref,
            "amount": float(anomaly.transaction.amount),
            "currency": anomaly.transaction.currency,
            "merchant_name": anomaly.transaction.merchant_name,
            "category": anomaly.transaction.category,
            "occurred_at": anomaly.transaction.occurred_at.isoformat(),
        }
        prompt = format_anomaly_prompt(anomaly_dict, transaction_dict)

        start_time = time.perf_counter()
        result = await client.generate_explanation(prompt)
        duration_ms = round((time.perf_counter() - start_time) * 1000, 2)

        # Store in LRU cache for identical future violations
        explanation_cache.set(cache_key, result)

        exp = ExplanationService._persist_or_update_explanation(
            session=session,
            anomaly=anomaly,
            cache_key=cache_key,
            result=result,
            duration_ms=duration_ms,
        )

        logger.info(
            "explanation_generated_via_llm",
            anomaly_id=str(anomaly.id),
            provider=result.provider,
            model=result.model,
            duration_ms=duration_ms,
            cost_usd=exp.estimated_cost_usd,
        )
        return exp, False

    @staticmethod
    def _persist_or_update_explanation(
        session: Session,
        anomaly: Anomaly,
        cache_key: str,
        result: LLMExplanationResult,
        duration_ms: float,
    ) -> AnomalyExplanation:
        """Persists a new AnomalyExplanation record or updates an existing one in-place."""
        cost_usd = calculate_token_cost(
            provider=result.provider,
            model=result.model,
            prompt_tokens=result.prompt_tokens,
            completion_tokens=result.completion_tokens,
        )

        exp = anomaly.explanation
        if exp is not None:
            exp.cache_key = cache_key
            exp.explanation_text = result.explanation_text
            exp.risk_assessment = result.risk_assessment
            exp.recommended_action = result.recommended_action
            exp.provider = result.provider
            exp.model = result.model
            exp.prompt_tokens = result.prompt_tokens
            exp.completion_tokens = result.completion_tokens
            exp.estimated_cost_usd = cost_usd
            exp.generation_duration_ms = duration_ms
        else:
            exp = AnomalyExplanation(
                anomaly_id=anomaly.id,
                cache_key=cache_key,
                explanation_text=result.explanation_text,
                risk_assessment=result.risk_assessment,
                recommended_action=result.recommended_action,
                provider=result.provider,
                model=result.model,
                prompt_tokens=result.prompt_tokens,
                completion_tokens=result.completion_tokens,
                estimated_cost_usd=cost_usd,
                generation_duration_ms=duration_ms,
            )
            session.add(exp)

        session.commit()
        session.refresh(exp)
        return exp

    @staticmethod
    async def generate_background_explanation(
        anomaly_id: uuid.UUID,
        llm_client: BaseLLMClient | None = None,
        session_factory: sessionmaker[Session] | None = None,
    ) -> None:
        """Background worker task generating explanation for high-priority/critical anomalies."""
        factory = session_factory or SessionLocal
        with factory() as db:
            try:
                await ExplanationService.get_or_generate_explanation(
                    session=db,
                    anomaly_id=anomaly_id,
                    force_regenerate=False,
                    llm_client=llm_client,
                )
            except Exception as exc:
                logger.warning(
                    "background_explanation_generation_failed",
                    anomaly_id=str(anomaly_id),
                    error=str(exc),
                )
