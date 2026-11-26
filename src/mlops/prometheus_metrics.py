from __future__ import annotations

from prometheus_client import Counter, Gauge, Histogram

# ── Rule Engine Metrics ──────────────────────────────────────────────────────
RULE_HITS = Counter(
    "anomoly_rule_hits_total",
    "Total rule triggers across transactions",
    ["rule_type", "rule_id", "severity"],
)

RULE_FALSE_POSITIVES = Counter(
    "anomoly_rule_false_positives_total",
    "Rules flagged on transactions subsequently dismissed in human feedback triage",
    ["rule_type"],
)

CONTRACT_VIOLATIONS = Counter(
    "anomoly_contract_violations_total",
    "Smart and deterministic contract rule violations",
    ["contract_type", "violation_type"],
)

RULE_HIT_RATE_GAUGE = Gauge(
    "anomoly_rule_hit_rate_7d",
    "Estimated rule hit rate over rolling 7-day window",
    ["rule_type"],
)

# ── ML Model Metrics ─────────────────────────────────────────────────────────
ML_INFERENCE_LATENCY = Histogram(
    "anomoly_ml_inference_latency_seconds",
    "Inference latency per ML tier",
    ["tier", "model_name"],
    buckets=[0.001, 0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0],
)

MODEL_ACCURACY_GAUGE = Gauge(
    "anomoly_model_accuracy_live",
    "Latest validation or feedback accuracy for active model",
    ["model_name", "tier"],
)

MODEL_TRAINING_COUNTER = Counter(
    "anomoly_model_training_runs_total",
    "Total model training jobs executed",
    ["model_name", "trigger_reason"],
)

# ── Pipeline Orchestration Metrics ───────────────────────────────────────────
PIPELINE_LATENCY = Histogram(
    "anomoly_pipeline_latency_seconds",
    "End-to-end multi-tier detection pipeline execution time",
    buckets=[0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.0, 5.0],
)

ANOMALIES_DETECTED = Counter(
    "anomoly_detections_total",
    "Total anomaly records created by detection method and severity",
    ["detection_method", "severity"],
)

TIER_CONTRIBUTION = Counter(
    "anomoly_tier_contribution_total",
    "Count of anomalies contributed per pipeline tier",
    ["tier"],
)

PIPELINE_SHORT_CIRCUITS = Counter(
    "anomoly_pipeline_short_circuits_total",
    "Count of transactions short-circuited due to critical anomaly detection",
    [],
)

# ── Decision & LLM Engine Metrics ────────────────────────────────────────────
LLM_LATENCY = Histogram(
    "anomoly_llm_latency_seconds",
    "LLM API or local inference latency per engine",
    ["engine"],
    buckets=[0.05, 0.1, 0.25, 0.5, 1.0, 2.0, 5.0, 10.0],
)

JEV_DECISIONS = Counter(
    "anomoly_jev_decisions_total",
    "Decisions produced by JEV / Laya decision pre-filtering engine",
    ["action"],
)

JEV_CONFIDENCE = Histogram(
    "anomoly_jev_confidence_score",
    "Distribution of confidence scores from decision pre-filtering",
    buckets=[0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.85, 0.9, 0.95, 1.0],
)

LLM_ERRORS = Counter(
    "anomoly_llm_errors_total",
    "Total errors encountered during LLM calls",
    ["engine", "error_type"],
)

LAYA_FALLBACKS = Counter(
    "anomoly_laya_fallbacks_total",
    "Number of times Laya engine fell back to heuristic or mock engine",
    [],
)
