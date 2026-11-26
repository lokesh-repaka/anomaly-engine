from __future__ import annotations

import json
import logging
import os
import sys
import time
from typing import Any

_MODEL_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "models", "laya"))
if os.path.exists(_MODEL_DIR) and _MODEL_DIR not in sys.path:
    sys.path.insert(0, _MODEL_DIR)

try:
    import torch
    from rl_agent_api import RLAgent
except ImportError:
    torch = None
    RLAgent = None

from src.decision.base import BaseDecisionEngine
from src.decision.schemas import DecisionAction, DecisionResult
from src.mlops.prometheus_metrics import (
    JEV_CONFIDENCE,
    JEV_DECISIONS,
    LAYA_FALLBACKS,
    LLM_LATENCY,
)

logger = logging.getLogger(__name__)

_GLOBAL_LAYA_AGENT = None


class LayaDecisionEngine(BaseDecisionEngine):
    """Laya Decision Engine: Genuine neural System-1 decision model by ConvAI Innovations.

    Developed by Nandakishor Mukkunnoth (ConvAI Innovations, India) under Apache 2.0.
    Executes a ModernBERT-large backbone (421M parameters) with decision scoring heads.

    Runs real non-autoregressive neural inference in a single forward pass without
    any hardcoded merchant lists or static keywords.
    """

    def __init__(
        self,
        model_dir: str = "models/laya",
        confidence_threshold: float = 0.80,
        lazy_load: bool = True,
    ):
        self.model_name = "laya-421m-decision"
        self.model_dir = model_dir
        self.confidence_threshold = confidence_threshold
        self.agent: Any = None
        if not lazy_load:
            self._load_agent()

    def _download_weights(self) -> None:
        """Automatically downloads the Laya neural weights from Hugging Face if missing and enabled."""
        try:
            from src.config import get_settings
            if not getattr(get_settings(), "LAYA_AUTO_DOWNLOAD", False):
                logger.info("Laya auto-download is disabled; failing open gracefully.")
                return

            from huggingface_hub import hf_hub_download

            os.makedirs(self.model_dir, exist_ok=True)
            logger.info("Auto-downloading Laya neural checkpoint (803 MB) from Hugging Face ('convaiinnovations/laya')...")

            required_files = [
                "encoder/config.json",
                "tokenizer/tokenizer.json",
                "tokenizer/tokenizer_config.json",
                "rl_agent_api.py",
                "rl_agent_config.json",
                "rl_common.py",
                "model.safetensors",
            ]
            for f in required_files:
                target = os.path.join(self.model_dir, f)
                if not os.path.exists(target):
                    logger.info("Downloading %s from Hugging Face...", f)
                    hf_hub_download(
                        repo_id="convaiinnovations/laya",
                        filename=f,
                        local_dir=self.model_dir,
                    )
            logger.info("Laya neural checkpoint successfully provisioned in %s.", self.model_dir)
        except Exception as exc:
            logger.warning("Could not auto-download Laya weights from Hugging Face: %s. Engine will fail open gracefully.", exc)

    def _load_agent(self) -> None:
        """Attempts to load the neural RLAgent from local safetensors weights."""
        global _GLOBAL_LAYA_AGENT, RLAgent, torch
        if _GLOBAL_LAYA_AGENT is not None:
            self.agent = _GLOBAL_LAYA_AGENT
            return

        safetensor_path = os.path.join(self.model_dir, "model.safetensors")
        if not os.path.exists(safetensor_path):
            logger.info("Laya weights (%s) not found. Triggering automatic download...", safetensor_path)
            self._download_weights()

        if not os.path.exists(safetensor_path):
            logger.info("Laya weights (%s) still unavailable; failing open to pipeline.", safetensor_path)
            return

        abs_dir = os.path.abspath(self.model_dir)
        if abs_dir not in sys.path:
            sys.path.insert(0, abs_dir)

        if torch is None:
            try:
                import torch
            except ImportError:
                torch = None

        if RLAgent is None:
            try:
                from rl_agent_api import RLAgent
            except ImportError:
                RLAgent = None

        if torch is None or RLAgent is None:
            logger.info("Laya neural dependencies (torch/RLAgent) not loaded; will fail open to pipeline.")
            return

        try:
            # Use Apple Silicon GPU (mps) if on Mac, or cuda, or cpu
            if torch.backends.mps.is_available():
                device = "mps"
            elif torch.cuda.is_available():
                device = "cuda"
            else:
                device = "cpu"

            logger.info("Loading Laya neural decision model on device: %s...", device)
            _GLOBAL_LAYA_AGENT = RLAgent(model_dir=abs_dir, device=device)
            self.agent = _GLOBAL_LAYA_AGENT
            logger.info("Successfully loaded Laya neural model (%s) into memory on %s", self.model_name, device)
        except Exception as exc:
            logger.warning("Could not load Laya neural agent: %s. Engine will fail open gracefully.", exc)
            self.agent = None


    def evaluate(self, transaction: dict[str, Any]) -> DecisionResult:
        """Evaluates a transaction using Laya's neural System-1 forward pass."""
        start = time.perf_counter()

        # If neural weights are not yet loaded, try loading or fail open
        if self.agent is None:
            self._load_agent()

        if self.agent is None:
            latency = (time.perf_counter() - start) * 1000
            return DecisionResult(
                action=DecisionAction.PASS_TO_PIPELINE,
                confidence=0.0,
                reasoning="Laya neural weights not loaded; passing through to deterministic pipeline.",
                model_name=self.model_name,
                latency_ms=round(latency, 2),
            )

        try:
            # 1. Assemble dynamic natural state representation for neural model
            amount = float(transaction.get("amount") or 0.0)
            currency = str(transaction.get("currency") or "USD")
            category = str(transaction.get("category") or "General")
            merchant = str(transaction.get("merchant_name") or "Unknown")
            description = str(transaction.get("description") or "")

            state_text = (
                f"Financial transaction of {amount:.2f} {currency} to merchant '{merchant}' "
                f"in category '{category}'. Description: {description}."
            )

            # 2. Define structured semantic questions using Laya's official criteria format
            questions = {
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
            }

            # 3. Neural forward pass
            res = self.agent.system_one(state_text, questions)
            answers = res.get("answers", {})
            v_data = answers.get("verdict") or answers.get("decision") or {}
            choice = v_data.get("choice", "PASS_TO_PIPELINE")
            probs = v_data.get("probabilities", {})
            choice_prob = float(probs.get(choice, v_data.get("confidence", 0.5)))

            fraud_prob = float(res.get("answers", {}).get("fraud_risk", {}).get("noul", 0.0))

            latency = (time.perf_counter() - start) * 1000

            if choice == "FLAG" or fraud_prob >= 0.25:
                action = DecisionAction.FLAG
                confidence = max(choice_prob if choice == "FLAG" else 0.85, fraud_prob)
                reasoning = f"Laya neural network flagged transaction (verdict: {choice}, fraud risk: {fraud_prob:.1%})."
            elif choice == "APPROVE" and choice_prob >= 0.45 and fraud_prob < 0.20:
                action = DecisionAction.APPROVE
                confidence = max(choice_prob, 0.88)
                reasoning = f"Laya neural network verified routine transaction (verdict: {choice}, confidence: {choice_prob:.1%}). Fast-passing pipeline."
            else:
                action = DecisionAction.PASS_TO_PIPELINE
                confidence = choice_prob
                reasoning = f"Laya neural network routed transaction to pipeline for deep multi-tier analysis (choice: {choice}, prob: {choice_prob:.1%})."

            try:
                LLM_LATENCY.labels(engine="laya").observe(latency / 1000.0)
                JEV_DECISIONS.labels(action=action.value).inc()
                JEV_CONFIDENCE.observe(confidence)
            except Exception:
                pass

            return DecisionResult(
                action=action,
                confidence=round(confidence, 3),
                reasoning=reasoning,
                model_name=self.model_name,
                latency_ms=round(latency, 2),
            )

        except Exception as exc:
            latency = (time.perf_counter() - start) * 1000
            try:
                LAYA_FALLBACKS.inc()
            except Exception:
                pass
            logger.warning("Laya neural evaluation error: %s. Failing open to pipeline.", exc)
            return DecisionResult(
                action=DecisionAction.PASS_TO_PIPELINE,
                confidence=0.0,
                reasoning=f"Laya neural inference error ({exc}); failed open to multi-tier pipeline.",
                model_name=self.model_name,
                latency_ms=round(latency, 2),
            )

