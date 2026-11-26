"""Seed script for AnomalyEngine.

Generates realistic initial data for development and demonstration:
- Default rules across tiers (Threshold, Duplicate, Velocity, Statistical, Contract)
- Sample vendor contract with clauses
- Realistic transactions (normal baseline + anomalies)
- Detection execution producing real anomalies across tiers

Usage:
    python -m scripts.seed_data [--clean] [--count 50] [--tenant-id default-tenant]
"""

from __future__ import annotations

import argparse
import datetime
import random
import sys
import uuid

from sqlalchemy import delete, select
from src.core.constants import (
    DEFAULT_TENANT_ID,
    ClauseType,
    RuleType,
    Severity,
)
from src.database import SessionLocal, init_db
from src.models.anomaly import Anomaly
from src.models.contract import Contract, ContractClause
from src.models.explanation import AnomalyExplanation
from src.models.features import TransactionFeatures
from src.models.feedback import AnomalyFeedback
from src.models.job import Job
from src.models.rule import Rule
from src.models.transaction import Transaction
from src.models.webhook import WebhookSubscription
from src.services.detection_pipeline import DetectionPipeline


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Seed database with initial data.")
    parser.add_argument("--clean", action="store_true", help="Clear existing tenant data before seeding.")
    parser.add_argument("--count", type=int, default=50, help="Number of seed transactions to generate.")
    parser.add_argument("--tenant-id", type=str, default=DEFAULT_TENANT_ID, help="Tenant ID to seed.")
    return parser.parse_args()


def clean_tenant_data(session, tenant_id: str) -> None:
    print(f"Cleaning existing records for tenant '{tenant_id}'...")
    session.execute(delete(Anomaly).where(Anomaly.tenant_id == tenant_id))
    session.execute(delete(Transaction).where(Transaction.tenant_id == tenant_id))
    session.execute(delete(Contract).where(Contract.tenant_id == tenant_id))
    session.execute(delete(Rule).where(Rule.tenant_id == tenant_id))
    session.execute(delete(Job).where(Job.tenant_id == tenant_id))
    session.execute(delete(WebhookSubscription).where(WebhookSubscription.tenant_id == tenant_id))
    session.commit()
    print("   -> Existing tenant data cleared.")


def seed_rules(session, tenant_id: str) -> list[Rule]:
    print("1. Seeding Detection Rules...")
    rules_def = [
        {
            "name": "High Value Transaction Threshold",
            "description": "Flags single transactions exceeding $10,000 threshold.",
            "rule_type": RuleType.THRESHOLD.value,
            "severity": Severity.HIGH.value,
            "parameters": {"max_amount": 10000.0},
            "is_active": True,
        },
        {
            "name": "Duplicate Transaction Trap",
            "description": "Flags identical transaction amounts from the same merchant within a 15-minute window.",
            "rule_type": RuleType.DUPLICATE.value,
            "severity": Severity.CRITICAL.value,
            "parameters": {"time_window_minutes": 15, "match_fields": ["amount", "merchant_name", "account_id"]},
            "is_active": True,
        },
        {
            "name": "High Frequency Velocity Spike",
            "description": "Alerts when an account exceeds 5 transactions within a 1-hour window.",
            "rule_type": RuleType.FREQUENCY.value,
            "severity": Severity.MEDIUM.value,
            "parameters": {"max_count": 5, "window_minutes": 60},
            "is_active": True,
        },
        {
            "name": "Statistical Spending Anomaly",
            "description": "Flags transactions that deviate more than 3 standard deviations from account 30-day baseline.",
            "rule_type": RuleType.STATISTICAL.value,
            "severity": Severity.HIGH.value,
            "parameters": {"z_score_threshold": 3.0, "min_historical_txns": 3},
            "is_active": True,
        },
        {
            "name": "Vendor SLA & Contract Compliance",
            "description": "Enforces pre-approved master vendor agreement ceilings and discount rates.",
            "rule_type": RuleType.CONTRACT.value,
            "severity": Severity.HIGH.value,
            "parameters": {"enforce_clauses": True},
            "is_active": True,
        },
    ]

    created = []
    for r_data in rules_def:
        existing = session.execute(
            select(Rule).where(Rule.tenant_id == tenant_id, Rule.name == r_data["name"])
        ).scalar_one_or_none()

        if not existing:
            rule = Rule(
                tenant_id=tenant_id,
                name=r_data["name"],
                description=r_data["description"],
                rule_type=r_data["rule_type"],
                severity=r_data["severity"],
                parameters=r_data["parameters"],
                is_active=r_data["is_active"],
            )
            session.add(rule)
            created.append(rule)
        else:
            created.append(existing)

    session.commit()
    print(f"   -> {len(created)} detection rules ready.")
    return created


def seed_contracts(session, tenant_id: str) -> list[Contract]:
    print("2. Seeding Vendor Contracts...")
    now = datetime.datetime.now(datetime.timezone.utc)

    contracts_def = [
        {
            "name": "Acme Cloud Master SLA",
            "vendor_id": "Acme Cloud Infrastructure Ltd",
            "account_id": "ACC-8921",
            "effective_from": now - datetime.timedelta(days=90),
            "effective_to": now + datetime.timedelta(days=275),
            "clauses": [
                {"clause_type": ClauseType.MAX_AMOUNT.value, "parameter_name": "max_amount", "parameter_value": 25000.0},
                {"clause_type": ClauseType.DISCOUNT_RATE.value, "parameter_name": "discount_rate", "parameter_value": 15.0},
            ],
        },
        {
            "name": "Global Office Logistics Agreement",
            "vendor_id": "Global Office Logistics Inc",
            "account_id": "ACC-4490",
            "effective_from": now - datetime.timedelta(days=120),
            "effective_to": now + datetime.timedelta(days=245),
            "clauses": [
                {"clause_type": ClauseType.MAX_AMOUNT.value, "parameter_name": "max_amount", "parameter_value": 5000.0},
            ],
        },
    ]

    created = []
    for c_data in contracts_def:
        existing = session.execute(
            select(Contract).where(Contract.tenant_id == tenant_id, Contract.name == c_data["name"])
        ).scalar_one_or_none()

        if not existing:
            contract = Contract(
                tenant_id=tenant_id,
                name=c_data["name"],
                vendor_id=c_data["vendor_id"],
                account_id=c_data["account_id"],
                effective_from=c_data["effective_from"],
                effective_to=c_data["effective_to"],
                is_active=True,
            )
            session.add(contract)
            session.flush()

            for cl in c_data["clauses"]:
                clause = ContractClause(
                    contract_id=contract.id,
                    clause_type=cl["clause_type"],
                    parameter_name=cl["parameter_name"],
                    parameter_value=cl["parameter_value"],
                    severity=Severity.HIGH.value,
                )
                session.add(clause)

            created.append(contract)
        else:
            created.append(existing)

    session.commit()
    print(f"   -> {len(created)} vendor contracts seeded.")
    return created


def seed_transactions_and_detect(session, tenant_id: str, count: int) -> None:
    print(f"3. Generating {count} transactions and executing detection pipeline...")
    now = datetime.datetime.now(datetime.timezone.utc)
    pipeline = DetectionPipeline()

    accounts = ["ACC-8921", "ACC-4490", "ACC-1200", "ACC-3140", "ACC-5520"]
    categories = ["Wire Transfer", "ACH Payment", "Card Payment", "Cloud Infrastructure", "Office Supplies"]

    # 1. First insert normal baseline transactions
    baseline_count = max(10, count - 8)
    for i in range(baseline_count):
        acc = random.choice(accounts)
        cat = random.choice(categories)
        amount = round(random.uniform(50.0, 1200.0), 2)
        occurred = now - datetime.timedelta(days=random.randint(1, 20), hours=random.randint(1, 23))

        txn = Transaction(
            tenant_id=tenant_id,
            account_id=acc,
            amount=amount,
            currency="USD",
            category=cat,
            merchant_name=f"Merchant {acc[-4:]}",
            transaction_ref=f"TXN-BASE-{i:04d}",
            occurred_at=occurred,
        )
        session.add(txn)

    session.commit()

    # 2. Targeted transactions designed to trigger detection tiers
    trigger_cases = [
        # Threshold breach (>$10,000)
        {
            "account_id": "ACC-8921",
            "amount": 48500.0,
            "category": "Wire Transfer",
            "merchant_name": "Offshore Partner LLC",
            "description": "Large cross-border disbursement",
        },
        # Contract violation (> $25,000 max amount clause)
        {
            "account_id": "ACC-8921",
            "amount": 32000.0,
            "category": "Cloud Infrastructure",
            "vendor_name": "Acme Cloud Infrastructure Ltd",
            "merchant_name": "Acme Cloud Infrastructure Ltd",
            "description": "Monthly compute surge over contract ceiling",
        },
        # Statistical spending spike
        {
            "account_id": "ACC-3140",
            "amount": 9500.0,
            "category": "Card Payment",
            "merchant_name": "Luxury Electronics Retail",
            "description": "Unusual retail transaction",
        },
        # Duplicate transactions (pair within 5 minutes)
        {
            "account_id": "ACC-4490",
            "amount": 1450.0,
            "category": "ACH Payment",
            "merchant_name": "Apex Office Logistics",
            "description": "Invoice payment attempt 1",
        },
        {
            "account_id": "ACC-4490",
            "amount": 1450.0,
            "category": "ACH Payment",
            "merchant_name": "Apex Office Logistics",
            "description": "Duplicate invoice submission",
        },
    ]

    detected_anomalies_count = 0
    for idx, case in enumerate(trigger_cases):
        occurred = now - datetime.timedelta(hours=idx * 2 + 1)
        meta = {}
        if case.get("vendor_name"):
            meta["vendor_name"] = case["vendor_name"]
        if case.get("description"):
            meta["description"] = case["description"]

        txn = Transaction(
            tenant_id=tenant_id,
            account_id=case["account_id"],
            amount=case["amount"],
            currency="USD",
            category=case["category"],
            merchant_name=case.get("merchant_name"),
            metadata_json=meta,
            transaction_ref=f"TXN-SPEC-{idx:03d}",
            occurred_at=occurred,
        )
        session.add(txn)
        session.commit()

        # Run transaction through real detection pipeline
        pipe_res = pipeline.evaluate(txn, session)
        session.commit()
        detected_anomalies_count += len(pipe_res.anomalies)

    print(f"   -> Seeded transactions complete. Detection flagged {detected_anomalies_count} real anomalies.")


def main() -> None:
    args = parse_args()
    print("=== Starting AnomalyEngine Seed Script ===")
    init_db()

    session = SessionLocal()
    try:
        if args.clean:
            clean_tenant_data(session, args.tenant_id)

        seed_rules(session, args.tenant_id)
        seed_contracts(session, args.tenant_id)
        seed_transactions_and_detect(session, args.tenant_id, args.count)

        print("=== Seeding Successfully Completed! ===")
    except Exception as exc:
        session.rollback()
        print(f"ERROR: Seeding failed: {exc}", file=sys.stderr)
        raise
    finally:
        session.close()


if __name__ == "__main__":
    main()
