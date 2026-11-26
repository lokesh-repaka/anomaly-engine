#!/usr/bin/env python3
"""Automated Performance Benchmark & Baseline Measurement Script.

Follows the Universal Vibe Coding Playbook (ENGINEERING_DOCS_GUIDE.md).
Measures latency percentiles (p50, p90, p95, p99), concurrency throughput (RPS),
database connection pool behavior, and CSV bulk upload processing speed.
"""

# ruff: noqa: E402
from __future__ import annotations

import io
import statistics
import sys
import time
import uuid
from pathlib import Path

# Ensure project root is in sys.path
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import UTC, datetime, timedelta
from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy import select

from src.config import get_settings
from src.database import SessionLocal
from src.main import create_app
from src.ml.detector import IsolationForestDetector
from src.models.anomaly import Anomaly
from src.models.contract import Contract, ContractClause
from src.models.explanation import AnomalyExplanation
from src.models.features import TransactionFeatures
from src.models.feedback import AnomalyFeedback
from src.models.rule import Rule
from src.models.transaction import Transaction
from src.schemas.features import TransactionFeatureVector


def calculate_percentiles(latencies: list[float]) -> dict[str, float]:
    """Calculates min, mean, p50, p90, p95, p99, and max from latency list (in ms)."""
    if not latencies:
        return {"min": 0.0, "mean": 0.0, "p50": 0.0, "p90": 0.0, "p95": 0.0, "p99": 0.0, "max": 0.0}

    s = sorted(latencies)
    n = len(s)

    def pct(p: float) -> float:
        idx = int(round(p * (n - 1)))
        return round(s[idx], 2)

    return {
        "min": round(s[0], 2),
        "mean": round(statistics.mean(s), 2),
        "p50": pct(0.50),
        "p90": pct(0.90),
        "p95": pct(0.95),
        "p99": pct(0.99),
        "max": round(max(s), 2),
    }


def cleanup_benchmark_data() -> None:
    """Removes previous benchmark records from PostgreSQL to guarantee clean state."""
    with SessionLocal() as db:
        # Delete anomalies linked to benchmark transactions
        bench_tx_ids = list(
            db.scalars(
                select(Transaction.id).where(Transaction.transaction_ref.like("BENCH-%"))
            ).all()
        )
        if bench_tx_ids:
            bench_anomaly_ids = list(
                db.scalars(select(Anomaly.id).where(Anomaly.transaction_id.in_(bench_tx_ids))).all()
            )
            if bench_anomaly_ids:
                db.query(AnomalyExplanation).filter(
                    AnomalyExplanation.anomaly_id.in_(bench_anomaly_ids)
                ).delete(synchronize_session=False)
                db.query(AnomalyFeedback).filter(
                    AnomalyFeedback.anomaly_id.in_(bench_anomaly_ids)
                ).delete(synchronize_session=False)
            db.query(Anomaly).filter(Anomaly.transaction_id.in_(bench_tx_ids)).delete(
                synchronize_session=False
            )
            db.query(TransactionFeatures).filter(
                TransactionFeatures.transaction_id.in_(bench_tx_ids)
            ).delete(synchronize_session=False)
            db.query(Transaction).filter(Transaction.id.in_(bench_tx_ids)).delete(
                synchronize_session=False
            )

        # Delete benchmark rules
        bench_rule_ids = list(db.scalars(select(Rule.id).where(Rule.name.like("BENCH-%"))).all())
        if bench_rule_ids:
            db.query(Rule).filter(Rule.id.in_(bench_rule_ids)).delete(synchronize_session=False)

        # Delete benchmark contracts
        bench_contract_ids = list(
            db.scalars(select(Contract.id).where(Contract.name.like("BENCH-%"))).all()
        )
        if bench_contract_ids:
            db.query(ContractClause).filter(
                ContractClause.contract_id.in_(bench_contract_ids)
            ).delete(synchronize_session=False)
            db.query(Contract).filter(Contract.id.in_(bench_contract_ids)).delete(
                synchronize_session=False
            )

        db.commit()


def seed_benchmark_rules(client: TestClient) -> dict[str, str]:
    """Registers standard benchmark rules to evaluate real in-memory detection overhead."""
    # Active threshold rule
    r1 = client.post(
        "/api/v1/rules",
        json={
            "name": "BENCH-Threshold-Rule",
            "description": "Benchmark threshold rule",
            "rule_type": "THRESHOLD",
            "severity": "HIGH",
            "parameters": {"max_amount": 5000.00, "category": "ENTERPRISE"},
            "is_active": True,
        },
    )
    # Active duplicate rule
    r2 = client.post(
        "/api/v1/rules",
        json={
            "name": "BENCH-Duplicate-Rule",
            "description": "Benchmark duplicate rule",
            "rule_type": "DUPLICATE",
            "severity": "MEDIUM",
            "parameters": {"window_minutes": 10},
            "is_active": True,
        },
    )
    # Active statistical z-score rule
    r3 = client.post(
        "/api/v1/rules",
        json={
            "name": "BENCH-Statistical-Rule",
            "description": "Benchmark statistical z-score rule",
            "rule_type": "STATISTICAL",
            "severity": "HIGH",
            "parameters": {"threshold": 3.0, "min_samples": 5, "window_days": 30},
            "is_active": True,
        },
    )
    # Active contract with clause
    r4 = client.post(
        "/api/v1/contracts",
        json={
            "name": "BENCH-Contract-Agreement",
            "vendor_id": "BENCH-Vendor-Cloud",
            "effective_from": "2026-01-01T00:00:00Z",
            "effective_to": "2026-12-31T23:59:59Z",
            "is_active": True,
            "clauses": [
                {
                    "clause_type": "MAX_AMOUNT",
                    "parameter_name": "max_monthly_spend",
                    "parameter_value": "8000.00",
                    "severity": "HIGH",
                }
            ],
        },
    )
    return {
        "threshold_id": r1.json()["id"],
        "duplicate_id": r2.json()["id"],
        "statistical_id": r3.json()["id"],
        "contract_id": r4.json()["id"] if r4.status_code == 201 else "",
    }


def run_single_ingestion_benchmark(client: TestClient, count: int = 150) -> dict[str, Any]:
    """Measures sequential single transaction ingestion latency percentiles."""
    print(f"\n[1/4] Running Sequential Single Ingestion ({count} requests)...")
    latencies: list[float] = []
    successes = 0
    anomalies = 0

    base_time = datetime(2026, 9, 17, 10, 0, 0, tzinfo=UTC)

    # Warm up database connections and model caches
    for w in range(5):
        client.post(
            "/api/v1/transactions",
            json={
                "transaction_ref": f"BENCH-WARM-{uuid.uuid4().hex[:8]}-{w}",
                "account_id": "ACC-BENCH-WARM",
                "amount": 100.00,
                "currency": "USD",
                "category": "GENERAL",
                "occurred_at": base_time.isoformat(),
            },
        )

    start_total = time.perf_counter()
    for i in range(1, count + 1):
        payload = {
            "transaction_ref": f"BENCH-SEQ-{uuid.uuid4().hex[:8]}-{i:04d}",
            "account_id": f"ACC-BENCH-{i % 20:02d}",
            "amount": 7500.00 if i % 5 == 0 else 250.00,
            "currency": "USD",
            "category": "ENTERPRISE" if i % 5 == 0 else "GENERAL",
            "merchant_name": "BenchmarkCorp",
            "metadata": {"bench_idx": i},
            "occurred_at": (base_time + timedelta(seconds=i)).isoformat(),
        }
        t0 = time.perf_counter()
        resp = client.post("/api/v1/transactions", json=payload)
        t1 = time.perf_counter()

        elapsed_ms = (t1 - t0) * 1000
        latencies.append(elapsed_ms)

        if resp.status_code == 201:
            successes += 1
            anomalies += resp.json().get("anomalies_detected", 0)

    total_duration = time.perf_counter() - start_total
    rps = round(count / total_duration, 2)
    stats = calculate_percentiles(latencies)
    stats["total_requests"] = count
    stats["successes"] = successes
    stats["anomalies_detected"] = anomalies
    stats["rps"] = rps
    stats["total_duration_sec"] = round(total_duration, 2)

    return stats


def run_concurrent_ingestion_benchmark(
    app: Any, concurrency: int = 15, count: int = 150
) -> dict[str, Any]:
    """Measures ingestion throughput and connection pool behavior under concurrent load."""
    print(f"\n[2/4] Running Concurrent Ingestion (Concurrency={concurrency}, Requests={count})...")
    latencies: list[float] = []
    successes = 0
    errors = 0

    base_time = datetime(2026, 9, 17, 11, 0, 0, tzinfo=UTC)

    def send_request(idx: int) -> tuple[int, float]:
        with TestClient(app) as client:
            payload = {
                "transaction_ref": f"BENCH-CONC-{uuid.uuid4().hex[:8]}-{idx:04d}",
                "account_id": f"ACC-CONC-{idx % 10:02d}",
                "amount": 120.00 + (idx % 100),
                "currency": "USD",
                "category": "GENERAL",
                "merchant_name": "ConcurrentBench",
                "occurred_at": (base_time + timedelta(seconds=idx)).isoformat(),
            }
            t0 = time.perf_counter()
            resp = client.post("/api/v1/transactions", json=payload)
            t1 = time.perf_counter()
            return resp.status_code, (t1 - t0) * 1000

    start_total = time.perf_counter()
    with ThreadPoolExecutor(max_workers=concurrency) as executor:
        futures = [executor.submit(send_request, i) for i in range(1, count + 1)]
        for fut in as_completed(futures):
            status_code, elapsed_ms = fut.result()
            latencies.append(elapsed_ms)
            if status_code == 201:
                successes += 1
            else:
                errors += 1

    total_duration = time.perf_counter() - start_total
    rps = round(count / total_duration, 2)
    stats = calculate_percentiles(latencies)
    stats["concurrency"] = concurrency
    stats["total_requests"] = count
    stats["successes"] = successes
    stats["errors"] = errors
    stats["rps"] = rps
    stats["total_duration_sec"] = round(total_duration, 2)

    return stats


def run_csv_bulk_upload_benchmark(client: TestClient, rows_count: int = 1000) -> dict[str, Any]:
    """Measures end-to-end bulk CSV file upload throughput."""
    print(f"\n[3/4] Running Bulk CSV Upload Benchmark ({rows_count} rows)...")

    # Generate CSV payload
    header = (
        "transaction_ref,account_id,amount,currency,category,merchant_name,metadata,occurred_at"
    )
    lines = [header]
    base_time = datetime(2026, 9, 17, 12, 0, 0, tzinfo=UTC)
    for i in range(1, rows_count + 1):
        t = base_time + timedelta(seconds=i)
        is_high = i % 25 == 0
        amt = "8500.00" if is_high else f"{10.00 + i:.2f}"
        cat = "ENTERPRISE" if is_high else "OFFICE"
        ref = f"BENCH-CSV-{uuid.uuid4().hex[:6]}-{i:04d}"
        row = f"{ref},ACC-CSV-{i:04d},{amt},USD,{cat},CSVVendor,{{}},{t.isoformat()}"
        lines.append(row)

    content = "\n".join(lines) + "\n"
    files = {
        "file": (f"bench_{rows_count}.csv", io.BytesIO(content.encode("utf-8")), "text/csv"),
    }

    t0 = time.perf_counter()
    resp = client.post("/api/v1/transactions/upload", files=files)
    t1 = time.perf_counter()

    duration_sec = t1 - t0
    data = resp.json() if resp.status_code == 201 else {}

    return {
        "status_code": resp.status_code,
        "rows_count": rows_count,
        "duration_ms": round(duration_sec * 1000, 2),
        "server_reported_ms": data.get("processing_time_ms", 0.0),
        "rows_per_second": round(rows_count / duration_sec, 2),
        "successful_inserts": data.get("successful_inserts", 0),
        "anomalies_detected": data.get("anomalies_detected", 0),
        "skipped_duplicates": data.get("skipped_duplicates", 0),
        "failed_rows": data.get("failed_rows", 0),
    }


def run_query_benchmark(client: TestClient, queries_count: int = 100) -> dict[str, Any]:
    """Measures paginated & filtered read query latencies."""
    print(f"\n[4/4] Running Query & Filter Benchmark ({queries_count} read operations)...")
    latencies: list[float] = []
    successes = 0

    endpoints = [
        "/api/v1/transactions?page=1&page_size=20&sort_by=occurred_at&sort_order=desc",
        "/api/v1/transactions?min_amount=500&max_amount=10000&page=1&page_size=20",
        "/api/v1/anomalies?status=OPEN&page=1&page_size=20",
        "/api/v1/anomalies?severity=HIGH&page=1&page_size=20",
    ]

    start_total = time.perf_counter()
    for i in range(queries_count):
        url = endpoints[i % len(endpoints)]
        t0 = time.perf_counter()
        resp = client.get(url)
        t1 = time.perf_counter()

        elapsed_ms = (t1 - t0) * 1000
        latencies.append(elapsed_ms)
        if resp.status_code == 200:
            successes += 1

    total_duration = time.perf_counter() - start_total
    stats = calculate_percentiles(latencies)
    stats["total_queries"] = queries_count
    stats["successes"] = successes
    stats["rps"] = round(queries_count / total_duration, 2)
    stats["total_duration_sec"] = round(total_duration, 2)

    return stats


def run_ml_inference_microbenchmark(count: int = 1000) -> dict[str, Any]:
    """Measures isolated ML model scoring latency percentiles against < 30ms SLA."""
    print(f"\n[5/5] Running Isolated ML Inference Microbenchmark ({count} predictions)...")
    detector = IsolationForestDetector()
    vector = TransactionFeatureVector(
        account_avg_amount_30d=240.0,
        account_std_amount_30d=25.0,
        account_txn_count_7d=12,
        account_txn_count_24h=2,
        amount_to_avg_ratio=1.04,
        time_since_last_txn_hours=4.2,
        is_new_vendor=0,
        hour_of_day=14,
        day_of_week=3,
        amount_log=5.52,
    )
    latencies: list[float] = []
    start_total = time.perf_counter()
    for _ in range(count):
        t0 = time.perf_counter()
        _ = detector.score(vector)
        t1 = time.perf_counter()
        latencies.append((t1 - t0) * 1000)
    total_duration = time.perf_counter() - start_total

    stats = calculate_percentiles(latencies)
    stats["total_inferences"] = count
    stats["rps"] = round(count / total_duration, 2)
    stats["total_duration_sec"] = round(total_duration, 2)
    return stats


def run_multitenant_rbac_benchmark(client: TestClient, count: int = 150) -> dict[str, Any]:
    """Measures single transaction ingestion latency with tenant scoping and RBAC active."""
    print(f"\n[6/6] Running Multi-Tenant RBAC Ingestion Benchmark ({count} requests)...")
    from src.core.auth import create_access_token
    from src.core.constants import UserRole

    tenant = "BENCH-TENANT-C4"
    token = create_access_token("bench_ingest", UserRole.INGESTION_SERVICE, tenant)
    headers = {"Authorization": f"Bearer {token}", "X-Tenant-ID": tenant}

    latencies: list[float] = []
    successes = 0
    anomalies = 0
    base_time = datetime(2026, 9, 17, 13, 0, 0, tzinfo=UTC)

    start_total = time.perf_counter()
    for i in range(1, count + 1):
        payload = {
            "transaction_ref": f"BENCH-RBAC-{uuid.uuid4().hex[:8]}-{i:04d}",
            "account_id": f"ACC-RBAC-{i % 20:02d}",
            "amount": 7500.00 if i % 5 == 0 else 250.00,
            "currency": "USD",
            "category": "ENTERPRISE" if i % 5 == 0 else "GENERAL",
            "merchant_name": "RbacCorp",
            "metadata": {"bench_idx": i},
            "occurred_at": (base_time + timedelta(seconds=i)).isoformat(),
        }
        t0 = time.perf_counter()
        resp = client.post("/api/v1/transactions", json=payload, headers=headers)
        t1 = time.perf_counter()
        elapsed_ms = (t1 - t0) * 1000
        latencies.append(elapsed_ms)
        if resp.status_code == 201:
            successes += 1
            anomalies += resp.json().get("anomalies_detected", 0)

    total_duration = time.perf_counter() - start_total
    rps = round(count / total_duration, 2)
    stats = calculate_percentiles(latencies)
    stats["total_requests"] = count
    stats["successes"] = successes
    stats["anomalies_detected"] = anomalies
    stats["rps"] = rps
    stats["total_duration_sec"] = round(total_duration, 2)
    return stats


def print_summary_report(
    single_stats: dict[str, Any],
    conc_stats: dict[str, Any],
    csv_stats: dict[str, Any],
    query_stats: dict[str, Any],
    ml_stats: dict[str, Any],
    rbac_stats: dict[str, Any] | None = None,
) -> None:
    """Renders a clean ASCII summary table of baseline metrics."""
    print("\n" + "=" * 80)
    print("      FINANCIAL ANOMALY DETECTION PLATFORM — BASELINE BENCHMARK REPORT      ")
    print("=" * 80)

    header_str = (
        f"{'Benchmark Scenario':<30} | {'Count':<8} | {'p50 (ms)':<10} | "
        f"{'p95 (ms)':<10} | {'p99 (ms)':<10} | {'Throughput':<12}"
    )
    print(f"\n{header_str}")
    print("-" * 90)

    print(
        f"{'Single Ingestion (Tiers 1-3)':<30} | "
        f"{single_stats['total_requests']:<8} | "
        f"{single_stats['p50']:<10} | "
        f"{single_stats['p95']:<10} | "
        f"{single_stats['p99']:<10} | "
        f"{single_stats['rps']} req/s"
    )

    print(
        f"{'Concurrent Ingestion (c=15)':<30} | "
        f"{conc_stats['total_requests']:<8} | "
        f"{conc_stats['p50']:<10} | "
        f"{conc_stats['p95']:<10} | "
        f"{conc_stats['p99']:<10} | "
        f"{conc_stats['rps']} req/s"
    )

    print(
        f"{'Filtered Queries (Read)':<30} | "
        f"{query_stats['total_queries']:<8} | "
        f"{query_stats['p50']:<10} | "
        f"{query_stats['p95']:<10} | "
        f"{query_stats['p99']:<10} | "
        f"{query_stats['rps']} req/s"
    )

    print(
        f"{'ML Inference (Isolated)':<30} | "
        f"{ml_stats['total_inferences']:<8} | "
        f"{ml_stats['p50']:<10} | "
        f"{ml_stats['p95']:<10} | "
        f"{ml_stats['p99']:<10} | "
        f"{ml_stats['rps']} inf/s"
    )

    if rbac_stats:
        print(
            f"{'Multi-Tenant + RBAC Ingest':<30} | "
            f"{rbac_stats['total_requests']:<8} | "
            f"{rbac_stats['p50']:<10} | "
            f"{rbac_stats['p95']:<10} | "
            f"{rbac_stats['p99']:<10} | "
            f"{rbac_stats['rps']} req/s"
        )

    print("-" * 90)
    print("SLA & BUDGET VERIFICATIONS:")
    single_p95_pass = single_stats["p95"] < 80.0
    print(
        f"1. Single Ingestion Pipeline p95: {single_stats['p95']} ms "
        f"(Budget < 80.0 ms for Rules + Stats + ML): {'PASS ✅' if single_p95_pass else 'FAIL ❌'}"
    )
    if rbac_stats:
        rbac_p95_pass = rbac_stats["p95"] < 80.0
        print(
            f"1b. Multi-Tenant + RBAC Ingestion p95: {rbac_stats['p95']} ms "
            f"(Budget < 80.0 ms): {'PASS ✅' if rbac_p95_pass else 'FAIL ❌'}"
        )
    ml_p95_pass = ml_stats["p95"] < 30.0
    print(
        f"2. ML Inference Microbenchmark p95: {ml_stats['p95']} ms "
        f"(SLA Budget < 30.0 ms): {'PASS ✅' if ml_p95_pass else 'FAIL ❌'}"
    )
    csv_pass = csv_stats["duration_ms"] < 2000.0 or csv_stats["rows_per_second"] >= 500.0
    print(
        f"3. CSV Bulk Upload (1,000 rows): {csv_stats['duration_ms']} ms "
        f"({csv_stats['rows_per_second']} rows/sec, Target < 2,000ms / > 500 rows/s): "
        f"{'PASS ✅' if csv_pass else 'FAIL ❌'}"
    )
    print("=" * 80)


def main() -> None:
    print("=" * 80)
    print("Initializing Benchmark Suite against PostgreSQL 16...")
    settings = get_settings()
    # Disable rate limiting during benchmark so all requests measure actual pipeline execution
    settings.RATE_LIMIT_ENABLED = False
    print(f"Database URL: {settings.DATABASE_URL.split('@')[-1]}")
    print(f"Pool Size: {settings.DB_POOL_SIZE} (Max Overflow: {settings.DB_MAX_OVERFLOW})")
    print(f"ML Detection Enabled: {settings.ML_DETECTION_ENABLED}")
    print(f"Rate Limiting Enabled: {settings.RATE_LIMIT_ENABLED}")
    print("=" * 80)

    # 1. Clean previous run
    cleanup_benchmark_data()

    # 2. Initialize application
    app = create_app()

    with TestClient(app) as client:
        # 3. Seed benchmark rules
        rules = seed_benchmark_rules(client)
        print(f"Seeded benchmark rules: {rules}")

        # 4. Run benchmark scenarios
        single_stats = run_single_ingestion_benchmark(client, count=150)
        conc_stats = run_concurrent_ingestion_benchmark(app, concurrency=15, count=150)
        csv_stats = run_csv_bulk_upload_benchmark(client, rows_count=1000)
        query_stats = run_query_benchmark(client, queries_count=100)
        ml_stats = run_ml_inference_microbenchmark(count=1000)
        rbac_stats = run_multitenant_rbac_benchmark(client, count=150)

        # 5. Output summary
        print_summary_report(single_stats, conc_stats, csv_stats, query_stats, ml_stats, rbac_stats)

        # 6. Cleanup after benchmark
        cleanup_benchmark_data()
        print("\nBenchmark complete. Benchmark records cleaned up successfully.")


if __name__ == "__main__":
    main()
