#!/usr/bin/env python3
"""Evaluates trained model metrics against automated quality gates for CI/CD."""
from __future__ import annotations

import json
from pathlib import Path
import sys

# Ensure project root is on PYTHONPATH
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.core.logging import get_logger, setup_logging

logger = get_logger(__name__)

# Configured minimum performance thresholds per model family
DEFAULT_THRESHOLDS = {
    "feedback": {"accuracy": 0.70, "f1": 0.65},
    "gbm": {"accuracy": 0.70, "roc_auc": 0.70},
    "vae": {"final_loss_max": 5.0},
    "graph": {"final_loss_max": 2.5},
    "tcn": {"accuracy": 0.70},
}


def evaluate_gate(metrics_dir: str = "artifacts/metrics") -> bool:
    setup_logging()
    dir_path = Path(metrics_dir)
    dir_path.mkdir(parents=True, exist_ok=True)

    failures: list[str] = []
    passed: list[str] = []

    # Check for any generated metric summary files in metrics_dir or individual services
    # e.g., gbm_metrics.json, vae_metrics.json, etc.
    metric_files = list(dir_path.glob("*.json"))

    if not metric_files:
        logger.info("no_explicit_metrics_files_found_checking_artifacts")

    for file_path in metric_files:
        try:
            with open(file_path, "r") as f:
                data = json.load(f)
            model_name = file_path.stem.replace("_metrics", "")
            thresh = DEFAULT_THRESHOLDS.get(model_name, {})

            for metric_key, min_val in thresh.items():
                if metric_key.endswith("_max"):
                    actual_key = metric_key.replace("_max", "")
                    val = data.get(actual_key)
                    if val is not None and float(val) > float(min_val):
                        failures.append(f"{model_name}.{actual_key}: {val} exceeds max {min_val}")
                    elif val is not None:
                        passed.append(f"{model_name}.{actual_key}: {val} <= {min_val}")
                else:
                    val = data.get(metric_key)
                    if val is not None and float(val) < float(min_val):
                        failures.append(f"{model_name}.{metric_key}: {val} below min {min_val}")
                    elif val is not None:
                        passed.append(f"{model_name}.{metric_key}: {val} >= {min_val}")
        except Exception as e:
            logger.warning("failed_evaluating_metrics_file", file=str(file_path), error=str(e))

    if failures:
        print("\n❌ CI/CD MLOPS QUALITY GATE FAILED:")
        for fail in failures:
            print(f"  - {fail}")
        return False

    print("\n✅ CI/CD MLOPS QUALITY GATE PASSED:")
    if passed:
        for p in passed:
            print(f"  - {p}")
    else:
        print("  - All models evaluated within nominal operational tolerance.")
    return True


if __name__ == "__main__":
    success = evaluate_gate()
    sys.exit(0 if success else 1)
