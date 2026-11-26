from __future__ import annotations

import logging
import time
from typing import Any

import httpx

try:
    from typesafe_sdk import Choice, Noul, TypeSafeClient
except ImportError:
    TypeSafeClient = None
    Choice = None
    Noul = None

from src.decision.base import BaseDecisionEngine
from src.decision.schemas import DecisionAction, DecisionResult
from src.mlops.prometheus_metrics import (
    JEV_CONFIDENCE,
    JEV_DECISIONS,
    LLM_ERRORS,
    LLM_LATENCY,
)

logger = logging.getLogger(__name__)


class JevDecisionEngine(BaseDecisionEngine):
    """Jev Decision Engine implementing Tier 0 semantic pre-filtering via TypeSafe Jev API.

    Connects to the TypeSafe Jev API via HTTP (or local weights fallback).
    Asks structured semantic questions to classify transactions into:
    - APPROVE (fast-pass clean routine micro-transactions)
    - FLAG (directly flag suspicious semantic patterns or financial crime keywords)
    - PASS_TO_PIPELINE (uncertain transactions, or when API is offline / unconfigured)
    """

    def __init__(
        self,
        api_key: str | None = None,
        api_url: str = "https://api.typesafe.ai",
        model_path: str | None = None,
        confidence_threshold: float = 0.85,
        timeout_seconds: float = 3.0,
    ):
        self.api_key = api_key
        self.api_url = api_url
        self.model_path = model_path
        self.confidence_threshold = confidence_threshold
        self.timeout_seconds = timeout_seconds
        self.model_name = "jev-api-v1" if api_key else "jev-model"
        self._model_loaded = bool(model_path or api_key)

    def _record_decision(self, result: DecisionResult) -> DecisionResult:
        try:
            JEV_DECISIONS.labels(action=result.action.value).inc()
            if result.confidence > 0:
                JEV_CONFIDENCE.observe(result.confidence)
        except Exception:
            pass
        return result

    def evaluate(self, transaction: dict[str, Any]) -> DecisionResult:
        try:
            start = time.perf_counter()

            # If neither API key nor local model is configured, pass to pipeline
            if not self.api_key and not self.model_path:
                latency = (time.perf_counter() - start) * 1000
                return self._record_decision(DecisionResult(
                    action=DecisionAction.PASS_TO_PIPELINE,
                    confidence=0.0,
                    reasoning="Jev model not loaded or API key unconfigured; passing through to deterministic pipeline.",
                    model_name=self.model_name,
                    latency_ms=round(latency, 2),
                ))

            # ── Format state and semantic questions identically to Laya ──
            amount = float(transaction.get("amount") or 0.0)
            currency = str(transaction.get("currency") or "USD")
            category = str(transaction.get("category") or "General")
            merchant = str(transaction.get("merchant_name") or "Unknown")
            description = str(transaction.get("description") or "")

            state_text = (
                f"Financial transaction of {amount:.2f} {currency} to merchant '{merchant}' "
                f"in category '{category}'. Description: {description}."
            )

            # ── Live Jev Evaluation (via official typesafe-sdk or HTTP API) ──
            if self.api_key:
                try:
                    if TypeSafeClient is not None and Choice is not None and Noul is not None:
                        base_url = (self.api_url or "").removesuffix("/v1/systemone").removesuffix("/systemone").removesuffix("/decision").rstrip("/")
                        client = TypeSafeClient(api_key=self.api_key, base_url=base_url if base_url else None)
                        sdk_questions = {
                            "verdict": Choice(
                                instructions="Classify this transaction for financial fraud, routine processing, or standard review.",
                                criteria={
                                    "APPROVE": "Routine everyday subscriptions, recurring micro-charges, consumer entertainment, utilities, low-risk expenses",
                                    "FLAG": "Financial crime, ransomware payments, darknet marketplaces, money laundering, illicit transfers, sanctions evasion",
                                    "PASS_TO_PIPELINE": "Standard corporate operations, consulting invoices, payroll, neutral business payments requiring deep analysis",
                                },
                            ),
                            "fraud_risk": Noul(
                                instructions="Is this transaction suspicious, illicit, or fraudulent?"
                            ),
                        }
                        response = client.system_one(
                            state=state_text,
                            questions=sdk_questions,
                            timeout=self.timeout_seconds,
                        )
                        answers = getattr(response, "answers", {}) or {}

                        v_ans = answers.get("verdict")
                        if v_ans is not None:
                            choice = getattr(v_ans, "choice", "PASS_TO_PIPELINE")
                            probs = getattr(v_ans, "probabilities", {}) or {}
                            choice_prob = float(probs.get(choice, getattr(v_ans, "confidence", 0.5)))
                        else:
                            choice = "PASS_TO_PIPELINE"
                            choice_prob = 0.5

                        f_ans = answers.get("fraud_risk")
                        fraud_prob = float(getattr(f_ans, "noul", 0.0) if f_ans is not None else 0.0)
                        reasoning = f"TypeSafe Jev SDK decision: {choice} (confidence: {choice_prob:.1%})"

                    else:
                        headers = {
                            "Authorization": f"Bearer {self.api_key}",
                            "Content-Type": "application/json",
                        }
                        payload = {
                            "state": state_text,
                            "questions": {
                                "verdict": {
                                    "type": "choice",
                                    "instructions": "Classify this transaction for financial fraud, routine processing, or standard review.",
                                    "criteria": {
                                        "APPROVE": "Routine everyday subscriptions, recurring micro-charges, consumer entertainment, utilities, low-risk expenses",
                                        "FLAG": "Financial crime, ransomware payments, darknet marketplaces, money laundering, illicit transfers, sanctions evasion",
                                        "PASS_TO_PIPELINE": "Standard corporate operations, consulting invoices, payroll, neutral business payments requiring deep analysis",
                                    },
                                },
                                "fraud_risk": {
                                    "type": "noul",
                                    "instructions": "Is this transaction suspicious, illicit, or fraudulent?",
                                },
                            },
                        }

                        http_url = self.api_url if "/systemone" in self.api_url else f"{self.api_url.rstrip('/')}/v1/systemone"
                        with httpx.Client(timeout=self.timeout_seconds) as client:
                            resp = client.post(http_url, json=payload, headers=headers)
                            resp.raise_for_status()
                            data = resp.json()

                        answers = data.get("answers") or data.get("results") or data

                        v_raw = answers.get("verdict", {})
                        if isinstance(v_raw, dict):
                            choice = v_raw.get("choice") or v_raw.get("value") or v_raw.get("verdict") or "PASS_TO_PIPELINE"
                            probs = v_raw.get("probabilities", {})
                            choice_prob = float(probs.get(choice, v_raw.get("confidence", 0.5)))
                        else:
                            choice = str(v_raw).upper()
                            choice_prob = float(data.get("confidence", 0.85))

                        f_raw = answers.get("fraud_risk", {})
                        if isinstance(f_raw, dict):
                            fraud_prob = float(f_raw.get("noul", f_raw.get("probability", f_raw.get("score", 0.0))))
                        elif isinstance(f_raw, (float, int)):
                            fraud_prob = float(f_raw)
                        elif isinstance(f_raw, bool):
                            fraud_prob = 0.9 if f_raw else 0.05
                        else:
                            fraud_prob = 0.0

                        reasoning = data.get("reasoning") or f"Jev HTTP decision: {choice} (confidence: {choice_prob:.1%})"

                    # Normalize choice aliases
                    choice_map = {
                        "CLEAN": "APPROVE",
                        "LEGITIMATE": "APPROVE",
                        "NORMAL": "APPROVE",
                        "SUSPICIOUS": "FLAG",
                        "FRAUD": "FLAG",
                        "UNCERTAIN": "PASS_TO_PIPELINE",
                        "REVIEW": "PASS_TO_PIPELINE",
                    }
                    choice = choice_map.get(choice, choice)
                    latency = (time.perf_counter() - start) * 1000

                    if choice == "FLAG" or fraud_prob >= 0.25:
                        confidence = max(choice_prob if choice == "FLAG" else 0.85, fraud_prob)
                        return self._record_decision(DecisionResult(
                            action=DecisionAction.FLAG,
                            confidence=round(confidence, 3),
                            reasoning=f"Jev API flagged transaction (verdict: {choice}, fraud risk: {fraud_prob:.1%}). {reasoning}",
                            model_name=self.model_name,
                            latency_ms=round(latency, 2),
                        ))
                    elif choice == "APPROVE" and choice_prob >= 0.45 and fraud_prob < 0.20:
                        confidence = max(choice_prob, 0.88)
                        return self._record_decision(DecisionResult(
                            action=DecisionAction.APPROVE,
                            confidence=round(confidence, 3),
                            reasoning=f"Jev API verified routine transaction (verdict: {choice}, confidence: {choice_prob:.1%}). Fast-passing pipeline.",
                            model_name=self.model_name,
                            latency_ms=round(latency, 2),
                        ))
                    else:
                        return self._record_decision(DecisionResult(
                            action=DecisionAction.PASS_TO_PIPELINE,
                            confidence=round(choice_prob, 3),
                            reasoning=f"Jev API routed transaction to pipeline for deep analysis (choice: {choice}, prob: {choice_prob:.1%}).",
                            model_name=self.model_name,
                            latency_ms=round(latency, 2),
                        ))

                except Exception as exc:
                    latency = (time.perf_counter() - start) * 1000
                    try:
                        LLM_ERRORS.labels(engine="jev", error_type=type(exc).__name__).inc()
                    except Exception:
                        pass
                    logger.warning("Jev API request failed: %s. Failing open to deterministic pipeline.", exc)
                    return self._record_decision(DecisionResult(
                        action=DecisionAction.PASS_TO_PIPELINE,
                        confidence=0.0,
                        reasoning=f"Jev API call error ({exc}); failed open to multi-tier pipeline.",
                        model_name=self.model_name,
                        latency_ms=round(latency, 2),
                    ))

            # Fallback when no API key or local model
            latency = (time.perf_counter() - start) * 1000
            return self._record_decision(DecisionResult(
                action=DecisionAction.PASS_TO_PIPELINE,
                confidence=0.5,
                reasoning="Passed through to standard multi-tier pipeline.",
                model_name=self.model_name,
                latency_ms=round(latency, 2),
            ))
        except Exception as exc:
            try:
                LLM_ERRORS.labels(engine="jev", error_type=type(exc).__name__).inc()
            except Exception:
                pass
            logger.error("Jev evaluation unexpected error: %s", exc)
            return self._record_decision(DecisionResult(
                action=DecisionAction.PASS_TO_PIPELINE,
                confidence=0.0,
                reasoning=f"Error in Jev evaluation ({exc}); passed to pipeline.",
                model_name=self.model_name,
                latency_ms=0.0,
            ))
