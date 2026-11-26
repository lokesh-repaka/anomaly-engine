from __future__ import annotations

import datetime
from decimal import Decimal
from unittest.mock import MagicMock, patch

import pytest
from src.core.constants import AnomalyStatus, DetectionMethod, Severity
from src.decision.base import BaseDecisionEngine
from src.decision.jev_engine import JevDecisionEngine
from src.decision.mock_engine import MockDecisionEngine
from src.decision.schemas import DecisionAction, DecisionResult
from src.models.transaction import Transaction
from src.services.detection_pipeline import DetectionPipeline


class TestDecisionEngineInterface:
    def test_cannot_instantiate_abstract_base(self):
        with pytest.raises(TypeError):
            BaseDecisionEngine()  # type: ignore[abstract]


class TestMockDecisionEngine:
    def test_flags_suspicious_keywords(self):
        engine = MockDecisionEngine()
        txn = {
            "amount": 5000.0,
            "description": "Payment to darknet vendor for services",
            "merchant_name": "Unknown",
        }
        res = engine.evaluate(txn)
        assert res.action == DecisionAction.FLAG
        assert res.confidence >= 0.9
        assert "high-risk" in (res.reasoning or "").lower() or "crimes" in (res.reasoning or "").lower()
        assert res.latency_ms >= 0.0

    def test_approves_routine_micro_transactions(self):
        engine = MockDecisionEngine()
        txn = {
            "amount": 9.99,
            "description": "Monthly Spotify Family subscription",
            "merchant_name": "Spotify AB",
        }
        res = engine.evaluate(txn)
        assert res.action == DecisionAction.APPROVE
        assert res.confidence >= 0.9
        assert "routine" in (res.reasoning or "").lower()

    def test_passes_standard_transactions_to_pipeline(self):
        engine = MockDecisionEngine()
        txn = {
            "amount": 2500.0,
            "description": "Consulting invoice payout",
            "merchant_name": "Acme Advisory LLC",
        }
        res = engine.evaluate(txn)
        assert res.action == DecisionAction.PASS_TO_PIPELINE
        assert res.confidence == 0.5


class TestJevDecisionEngine:
    def test_graceful_pass_through_when_model_unconfigured(self):
        engine = JevDecisionEngine(model_path=None)
        txn = {"amount": 100.0, "description": "Test payment"}
        res = engine.evaluate(txn)
        assert res.action == DecisionAction.PASS_TO_PIPELINE
        assert res.confidence == 0.0
        assert "not loaded" in (res.reasoning or "").lower()

    def test_handles_evaluation_exception_gracefully(self):
        engine = JevDecisionEngine(model_path=None)
        engine._model_loaded = True

        with patch("time.perf_counter", side_effect=Exception("Simulated inference crash")):
            res = engine.evaluate({"amount": 50.0})
            assert res.action == DecisionAction.PASS_TO_PIPELINE
            assert "error" in (res.reasoning or "").lower()


class TestPipelineJevIntegration:
    @pytest.fixture
    def sample_txn(self):
        txn = Transaction(
            account_id="ACC-001",
            amount=Decimal("15.00"),
            currency="USD",
            category="GENERAL",
            merchant_name="Spotify",
            transaction_ref="TXN-JEV-001",
            tenant_id="default-tenant",
            occurred_at=datetime.datetime.now(datetime.timezone.utc),
            metadata_json={"description": "Spotify Subscription"},
        )
        txn.anomalies = []
        return txn

    def test_pipeline_with_mock_engine_fast_pass(self, sample_txn):
        mock_engine = MockDecisionEngine()
        pipeline = DetectionPipeline(decision_engine=mock_engine, fail_open=True)
        mock_session = MagicMock()

        with patch("src.services.detection_pipeline.get_settings") as mock_settings:
            mock_settings.return_value.JEV_ENABLED = True
            mock_settings.return_value.JEV_CONFIDENCE_THRESHOLD = 0.85
            mock_settings.return_value.ML_DETECTION_ENABLED = False

            res = pipeline.evaluate(sample_txn, mock_session, rules=[])
            assert res.short_circuited is True
            assert len(res.anomalies) == 0
            assert res.tier0_result is not None
            assert res.tier0_result.action == DecisionAction.APPROVE

    def test_pipeline_with_mock_engine_flag(self):
        mock_engine = MockDecisionEngine()
        pipeline = DetectionPipeline(decision_engine=mock_engine, fail_open=True)
        mock_session = MagicMock()

        suspicious_txn = Transaction(
            account_id="ACC-002",
            amount=Decimal("45000.00"),
            currency="USD",
            category="GENERAL",
            merchant_name="darknet merchant",
            transaction_ref="TXN-JEV-002",
            tenant_id="default-tenant",
            occurred_at=datetime.datetime.now(datetime.timezone.utc),
            metadata_json={"description": "Payment to darknet merchant"},
        )
        suspicious_txn.anomalies = []

        with patch("src.services.detection_pipeline.get_settings") as mock_settings:
            mock_settings.return_value.JEV_ENABLED = True
            mock_settings.return_value.JEV_CONFIDENCE_THRESHOLD = 0.85
            mock_settings.return_value.ML_DETECTION_ENABLED = False

            res = pipeline.evaluate(suspicious_txn, mock_session, rules=[])
            assert any(a.detection_method == DetectionMethod.JEV.value for a in res.anomalies)
            assert DetectionMethod.JEV.value in res.detection_methods_triggered


class TestLayaDecisionEngine:
    def test_laya_neural_evaluates_transaction(self):
        from src.decision.laya_engine import LayaDecisionEngine

        engine = LayaDecisionEngine()
        txn = {
            "amount": 9.99,
            "merchant_name": "Spotify",
            "description": "Family music subscription",
            "category": "Entertainment",
        }
        res = engine.evaluate(txn)
        assert res.action in (DecisionAction.APPROVE, DecisionAction.PASS_TO_PIPELINE)
        assert res.model_name == "laya-421m-decision"
        assert "laya" in (res.reasoning or "").lower()

    def test_laya_neural_routing_with_mocked_probabilities(self):
        from src.decision.laya_engine import LayaDecisionEngine

        engine = LayaDecisionEngine(lazy_load=True)
        mock_agent = MagicMock()
        mock_agent.system_one.return_value = {
            "answers": {
                "decision": {
                    "choice": "FLAG",
                    "probabilities": {"APPROVE": 0.05, "PASS_TO_PIPELINE": 0.10, "FLAG": 0.85},
                    "confidence": 0.85,
                }
            }
        }
        engine.agent = mock_agent

        txn = {"amount": 50000.0, "merchant_name": "Darknet Vendor"}
        res = engine.evaluate(txn)
        assert res.action == DecisionAction.FLAG
        assert res.confidence == 0.85
        assert "flagged" in (res.reasoning or "").lower()

    def test_laya_passes_standard_transactions(self):
        from src.decision.laya_engine import LayaDecisionEngine

        engine = LayaDecisionEngine(lazy_load=True)
        mock_agent = MagicMock()
        mock_agent.system_one.return_value = {
            "answers": {
                "decision": {
                    "choice": "PASS_TO_PIPELINE",
                    "probabilities": {"APPROVE": 0.30, "PASS_TO_PIPELINE": 0.60, "FLAG": 0.10},
                    "confidence": 0.60,
                }
            }
        }
        engine.agent = mock_agent


        txn = {"amount": 540.0, "merchant_name": "Office Depot"}
        res = engine.evaluate(txn)
        assert res.action == DecisionAction.PASS_TO_PIPELINE
        assert res.confidence == 0.60

    def test_factory_routing_laya_default_and_jev_with_key(self):
        from src.decision import get_decision_engine, LayaDecisionEngine, JevDecisionEngine

        mock_settings = MagicMock()
        mock_settings.JEV_ENGINE_TYPE = "laya"
        mock_settings.JEV_API_KEY = None
        mock_settings.JEV_CONFIDENCE_THRESHOLD = 0.85

        engine = get_decision_engine(mock_settings)
        assert isinstance(engine, LayaDecisionEngine)

        # When user adds Jev API key and selects jev:
        mock_settings.JEV_ENGINE_TYPE = "api"
        mock_settings.JEV_API_KEY = "ts_live_key_123"
        engine_jev = get_decision_engine(mock_settings)
        assert isinstance(engine_jev, JevDecisionEngine)
        assert engine_jev.api_key == "ts_live_key_123"


