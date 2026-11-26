"""Comprehensive synthetic demo data seed script for Sentinel AI Financial Anomaly Detection.

Populates realistic, production-grade demo data across:
- Rules (Threshold, Duplicate, Statistical, Contract, Frequency)
- Contracts & Clauses (AWS, Snowflake, Salesforce, Deloitte)
- Transactions & Feature vectors
- Anomalies (across all 5 detection methods, multiple accounts and severities)
- Anomaly AI Explanations & Threat Narratives
- Anomaly Audit Feedback
- Webhook Integrations
- Background Jobs & Operations Tracker
"""

import datetime
import decimal
import hashlib
import json
import uuid

from sqlalchemy import select, text
from src.core.constants import (
    AnomalyStatus,
    ClauseType,
    DEFAULT_TENANT_ID,
    DetectionMethod,
    RuleType,
    Severity,
)
from src.database import SessionLocal
from src.models.anomaly import Anomaly
from src.models.contract import Contract, ContractClause
from src.models.explanation import AnomalyExplanation
from src.models.features import TransactionFeatures
from src.models.feedback import AnomalyFeedback
from src.models.job import Job, JobStatus, JobType
from src.models.rule import Rule
from src.models.transaction import Transaction
from src.models.webhook import WebhookSubscription


def seed_demo_data():
    session = SessionLocal()
    now = datetime.datetime.now(datetime.timezone.utc)

    print("=== Starting Sentinel AI Comprehensive Data Seeding ===")

    try:
        # ---------------------------------------------------------------------
        # 1. Rules Seeding
        # ---------------------------------------------------------------------
        print("1. Seeding Rules...")
        demo_rules = [
            {
                "name": "High Value Transaction Threshold",
                "description": "Alerts when single transaction exceeds defined threshold of $10,000.00.",
                "rule_type": RuleType.THRESHOLD.value,
                "severity": Severity.HIGH.value,
                "parameters": {"max_amount": 10000.0},
                "is_active": True,
            },
            {
                "name": "Rapid Velocity Duplicate Spending",
                "description": "Flags identical transaction amounts from the same merchant within a 15-minute window.",
                "rule_type": RuleType.DUPLICATE.value,
                "severity": Severity.CRITICAL.value,
                "parameters": {"time_window_minutes": 15, "match_fields": ["amount", "merchant_name", "account_id"]},
                "is_active": True,
            },
            {
                "name": "Vendor Contract Price Discrepancy",
                "description": "Enforces pre-approved master vendor agreement ceilings and price schedules.",
                "rule_type": RuleType.CONTRACT.value,
                "severity": Severity.HIGH.value,
                "parameters": {"enforce_clauses": True, "strict_currency_check": True},
                "is_active": True,
            },
            {
                "name": "Unusual Spending Spike",
                "description": "Flags transactions that deviate more than 3 standard deviations from account historical baseline.",
                "rule_type": RuleType.STATISTICAL.value,
                "severity": Severity.MEDIUM.value,
                "parameters": {"std_dev_multiplier": 3.0, "lookback_days": 30},
                "is_active": True,
            },
            {
                "name": "Off-Hours Bulk Wire Velocity",
                "description": "Detects high-frequency outbound wire transactions initiated outside standard business hours.",
                "rule_type": RuleType.FREQUENCY.value,
                "severity": Severity.HIGH.value,
                "parameters": {"max_tx_per_hour": 3, "business_hours": [8, 18]},
                "is_active": True,
            },
            {
                "name": "Overseas Micro-Transaction Burst",
                "description": "Monitors account activity for sudden bursts of small foreign currency transactions indicative of card testing.",
                "rule_type": RuleType.FREQUENCY.value,
                "severity": Severity.MEDIUM.value,
                "parameters": {"burst_count": 5, "window_seconds": 60, "max_amount": 5.0},
                "is_active": True,
            },
        ]

        rules_by_name = {}
        for r_spec in demo_rules:
            existing = session.execute(
                select(Rule).where(
                    Rule.tenant_id == DEFAULT_TENANT_ID,
                    Rule.name == r_spec["name"]
                )
            ).scalars().first()

            if existing:
                existing.description = r_spec["description"]
                existing.parameters = r_spec["parameters"]
                existing.severity = r_spec["severity"]
                existing.is_active = r_spec["is_active"]
                rules_by_name[r_spec["name"]] = existing
            else:
                new_rule = Rule(
                    tenant_id=DEFAULT_TENANT_ID,
                    name=r_spec["name"],
                    description=r_spec["description"],
                    rule_type=r_spec["rule_type"],
                    severity=r_spec["severity"],
                    parameters=r_spec["parameters"],
                    is_active=r_spec["is_active"],
                )
                session.add(new_rule)
                rules_by_name[r_spec["name"]] = new_rule

        session.flush()
        print(f"   -> Rules seeded/synced ({len(rules_by_name)} active rules).")

        # ---------------------------------------------------------------------
        # 2. Contracts & Clauses Seeding
        # ---------------------------------------------------------------------
        print("2. Seeding Contracts & Clauses...")
        demo_contracts = [
            {
                "name": "AWS Enterprise Cloud Services Agreement",
                "vendor_id": "AWS-CORP",
                "account_id": "ACC-CORP-01",
                "effective_from": now - datetime.timedelta(days=180),
                "effective_to": now + datetime.timedelta(days=185),
                "clauses": [
                    {"clause_type": ClauseType.MAX_AMOUNT.value, "severity": Severity.HIGH.value, "parameter_name": "Monthly Max Spend", "parameter_value": decimal.Decimal("50000.00")},
                    {"clause_type": ClauseType.DISCOUNT_RATE.value, "severity": Severity.MEDIUM.value, "parameter_name": "Reserved Instance Discount", "parameter_value": decimal.Decimal("15.00")},
                ],
            },
            {
                "name": "Snowflake Cloud Data Warehouse Licensing",
                "vendor_id": "SNOWFLAKE-INC",
                "account_id": "ACC-ENG-02",
                "effective_from": now - datetime.timedelta(days=90),
                "effective_to": now + datetime.timedelta(days=275),
                "clauses": [
                    {"clause_type": ClauseType.MAX_AMOUNT.value, "severity": Severity.CRITICAL.value, "parameter_name": "Quarterly Compute Cap", "parameter_value": decimal.Decimal("120000.00")},
                    {"clause_type": ClauseType.MAX_UNIT_PRICE.value, "severity": Severity.HIGH.value, "parameter_name": "Per-Credit Unit Rate", "parameter_value": decimal.Decimal("4.50")},
                ],
            },
            {
                "name": "Salesforce CRM Enterprise Services",
                "vendor_id": "SALESFORCE-GLOBAL",
                "account_id": "ACC-OPS-03",
                "effective_from": now - datetime.timedelta(days=120),
                "effective_to": now + datetime.timedelta(days=245),
                "clauses": [
                    {"clause_type": ClauseType.MAX_AMOUNT.value, "severity": Severity.HIGH.value, "parameter_name": "Annual License Tier Max", "parameter_value": decimal.Decimal("75000.00")},
                ],
            },
            {
                "name": "Deloitte Strategic Risk Advisory SOW",
                "vendor_id": "DELOITTE-ADVISORY",
                "account_id": "ACC-FIN-04",
                "effective_from": now - datetime.timedelta(days=60),
                "effective_to": now + datetime.timedelta(days=300),
                "clauses": [
                    {"clause_type": ClauseType.MAX_AMOUNT.value, "severity": Severity.CRITICAL.value, "parameter_name": "Project Engagement Cap", "parameter_value": decimal.Decimal("250000.00")},
                    {"clause_type": ClauseType.MAX_UNIT_PRICE.value, "severity": Severity.MEDIUM.value, "parameter_name": "Consulting Hourly Rate Ceiling", "parameter_value": decimal.Decimal("350.00")},
                ],
            },
        ]

        for c_spec in demo_contracts:
            existing_c = session.execute(
                select(Contract).where(
                    Contract.tenant_id == DEFAULT_TENANT_ID,
                    Contract.name == c_spec["name"]
                )
            ).scalars().first()

            if not existing_c:
                contract = Contract(
                    tenant_id=DEFAULT_TENANT_ID,
                    name=c_spec["name"],
                    vendor_id=c_spec["vendor_id"],
                    account_id=c_spec["account_id"],
                    effective_from=c_spec["effective_from"],
                    effective_to=c_spec["effective_to"],
                    is_active=True,
                )
                session.add(contract)
                session.flush()

                for clause_spec in c_spec["clauses"]:
                    clause = ContractClause(
                        contract_id=contract.id,
                        clause_type=clause_spec["clause_type"],
                        severity=clause_spec["severity"],
                        parameter_name=clause_spec["parameter_name"],
                        parameter_value=clause_spec["parameter_value"],
                    )
                    session.add(clause)

        session.flush()
        print("   -> Contracts and clauses seeded.")

        # ---------------------------------------------------------------------
        # 3. Identifiable Transactions & Feature Vectors
        # ---------------------------------------------------------------------
        print("3. Seeding Realistic Transactions & Features...")
        tx_specs = [
            # High-value AWS overage transaction
            {
                "ref": "TX-AWS-2026-001",
                "account_id": "ACC-CORP-01",
                "amount": decimal.Decimal("78450.00"),
                "category": "Cloud Infrastructure",
                "merchant": "AWS-CORP",
                "time_offset_hours": 3,
                "is_anomalous": True,
                "anomaly_type": "CONTRACT",
                "severity": Severity.HIGH.value,
                "rule_name": "Vendor Contract Price Discrepancy",
                "details": {
                    "contract": "AWS Enterprise Cloud Services Agreement",
                    "clause_breached": "Monthly Max Spend",
                    "agreed_ceiling": "$50,000.00",
                    "actual_billed": "$78,450.00",
                    "variance": "+56.9%",
                    "variance_amount": "$28,450.00",
                },
                "status": AnomalyStatus.OPEN.value,
                "ai_explanation": {
                    "risk": "HIGH",
                    "explanation": "Account ACC-CORP-01 incurred an AWS infrastructure invoice of $78,450.00, exceeding the pre-negotiated enterprise ceiling of $50,000.00 by $28,450.00. Unscheduled multi-region GPU instance spin-ups were identified in cluster logs.",
                    "action": "Trigger vendor contract credit request with AWS Account Executive and audit auto-scaling groups in us-east-1.",
                },
            },
            # Rapid Velocity Duplicate Spending
            {
                "ref": "TX-WIRE-DUP-001",
                "account_id": "ACC-FIN-04",
                "amount": decimal.Decimal("45000.00"),
                "category": "Wire Transfer",
                "merchant": "Global Clearing Corp",
                "time_offset_hours": 6,
                "is_anomalous": False,
            },
            {
                "ref": "TX-WIRE-DUP-002",
                "account_id": "ACC-FIN-04",
                "amount": decimal.Decimal("45000.00"),
                "category": "Wire Transfer",
                "merchant": "Global Clearing Corp",
                "time_offset_hours": 6.1,  # 6 mins later
                "is_anomalous": True,
                "anomaly_type": "RULE",
                "severity": Severity.CRITICAL.value,
                "rule_name": "Rapid Velocity Duplicate Spending",
                "details": {
                    "matched_transaction_ref": "TX-WIRE-DUP-001",
                    "interval_seconds": 360,
                    "amount": "$45,000.00",
                    "beneficiary": "Global Clearing Corp",
                    "flag": "Identical Amount & Recipient Duplicate",
                },
                "status": AnomalyStatus.OPEN.value,
                "ai_explanation": {
                    "risk": "CRITICAL",
                    "explanation": "Potential duplicate outbound disbursement detected. A $45,000.00 wire transfer was submitted to Global Clearing Corp just 6 minutes following an identical $45,000.00 transfer from account ACC-FIN-04.",
                    "action": "Immediate wire hold recommended. Contact treasury operations desk to verify whether this was an unintended double-click submission.",
                },
            },
            # Unusual Spending Spike (Statistical)
            {
                "ref": "TX-TRAVEL-SPK-001",
                "account_id": "ACC-EXEC-05",
                "amount": decimal.Decimal("24800.00"),
                "category": "Travel & Entertainment",
                "merchant": "Luxe Aviation Charter",
                "time_offset_hours": 12,
                "is_anomalous": True,
                "anomaly_type": "STATISTICAL",
                "severity": Severity.MEDIUM.value,
                "rule_name": "Unusual Spending Spike",
                "details": {
                    "account_30d_avg": "$1,450.00",
                    "std_deviation": "$620.00",
                    "z_score": 37.66,
                    "deviation_multiple": "17.1x Historical Average",
                },
                "status": AnomalyStatus.CONFIRMED.value,
                "ai_explanation": {
                    "risk": "MEDIUM",
                    "explanation": "Executive corporate card incurred a $24,800.00 single charge with Luxe Aviation Charter. The 30-day baseline average for this account is $1,450.00, placing this transaction 37 standard deviations above norm.",
                    "action": "Confirmed by CFO executive assistant for emergency Board retreat travel. Logged into audit trail as valid business expense.",
                },
                "feedback": {
                    "decision": "CONFIRMED",
                    "reviewer": "sarah_cfo_audit",
                    "notes": "Emergency Board retreat chartered transport authorized by CFO office.",
                },
            },
            # Supervised Feedback Model Detection
            {
                "ref": "TX-OFFSHORE-901",
                "account_id": "ACC-OPS-03",
                "amount": decimal.Decimal("18950.00"),
                "category": "Consulting Services",
                "merchant": "Apex Consulting Panama",
                "time_offset_hours": 18,
                "is_anomalous": True,
                "anomaly_type": "SUPERVISED_FEEDBACK",
                "severity": Severity.HIGH.value,
                "details": {
                    "supervised_model_version": "v2.4-risk-ensemble",
                    "similarity_score": 0.941,
                    "matched_pattern": "Historical shell vendor invoicing pattern flagged in Q2 audit",
                    "confidence_score": "94.1%",
                },
                "status": AnomalyStatus.OPEN.value,
                "ai_explanation": {
                    "risk": "HIGH",
                    "explanation": "Supervised feedback detection model identified an 18,950.00 invoice from Apex Consulting Panama matching behavioral patterns previously marked as suspicious shell-company billing in past audits.",
                    "action": "Withhold payment release pending presentation of signed statement of work and deliverables signoff.",
                },
            },
            # AI ML Threat Intelligence Anomaly (Unsupervised Isolation Forest / Autoencoder)
            {
                "ref": "TX-ML-ANOM-301",
                "account_id": "ACC-ENG-02",
                "amount": decimal.Decimal("63400.00"),
                "category": "Software Procurement",
                "merchant": "VectorScale Systems",
                "time_offset_hours": 24,
                "is_anomalous": True,
                "anomaly_type": "ML",
                "severity": Severity.CRITICAL.value,
                "details": {
                    "model": "Isolation Forest & Multi-Variate Latent Autoencoder",
                    "outlier_score": -0.784,
                    "top_contributing_features": [
                        {"feature": "amount_to_avg_ratio", "value": 24.3, "importance": 0.42},
                        {"feature": "is_new_vendor", "value": 1.0, "importance": 0.31},
                        {"feature": "time_since_last_txn_hours", "value": 0.1, "importance": 0.18},
                    ],
                },
                "status": AnomalyStatus.OPEN.value,
                "ai_explanation": {
                    "risk": "CRITICAL",
                    "explanation": "Multi-variate AI model detected an extreme outlier score (-0.784). First-time transaction with vendor VectorScale Systems for $63,400.00, representing 24x the typical transaction size for this engineering unit.",
                    "action": "Require two-party executive authorization before ERP ledger posting.",
                },
            },
            # Legitimate / Dismissed Anomaly
            {
                "ref": "TX-DELOITTE-041",
                "account_id": "ACC-FIN-04",
                "amount": decimal.Decimal("125000.00"),
                "category": "Professional Services",
                "merchant": "Deloitte Consulting",
                "time_offset_hours": 30,
                "is_anomalous": True,
                "anomaly_type": "RULE",
                "severity": Severity.HIGH.value,
                "rule_name": "High Value Transaction Threshold",
                "details": {
                    "threshold": "$10,000.00",
                    "actual_amount": "$125,000.00",
                    "rule": "High Value Transaction Threshold",
                },
                "status": AnomalyStatus.DISMISSED.value,
                "feedback": {
                    "decision": "DISMISSED",
                    "reviewer": "lokesh_auditor",
                    "notes": "Verified against Deloitte SOW Milestone 2 deliverable. Pre-cleared in audit committee agenda.",
                },
                "ai_explanation": {
                    "risk": "LOW",
                    "explanation": "Scheduled $125,000 milestone invoice from Deloitte Consulting. Although exceeding standard threshold, expense aligns with approved fiscal master plan.",
                    "action": "Dismissed as legitimate pre-authorized milestone disbursement.",
                },
            },
            # Additional clean baseline transactions
            {
                "ref": "TX-CLEAN-101",
                "account_id": "ACC-CORP-01",
                "amount": decimal.Decimal("3450.00"),
                "category": "Office Supplies",
                "merchant": "Staples Business",
                "time_offset_hours": 36,
                "is_anomalous": False,
            },
            {
                "ref": "TX-CLEAN-102",
                "account_id": "ACC-ENG-02",
                "amount": decimal.Decimal("1200.00"),
                "category": "Software Subscription",
                "merchant": "GitHub Enterprise",
                "time_offset_hours": 40,
                "is_anomalous": False,
            },
            {
                "ref": "TX-CLEAN-103",
                "account_id": "ACC-OPS-03",
                "amount": decimal.Decimal("4500.00"),
                "category": "Logistics & Freight",
                "merchant": "FedEx Express",
                "time_offset_hours": 44,
                "is_anomalous": False,
            },
            {
                "ref": "TX-CLEAN-104",
                "account_id": "ACC-HR-06",
                "amount": decimal.Decimal("8200.00"),
                "category": "Employee Benefits",
                "merchant": "Fidelity Investments",
                "time_offset_hours": 48,
                "is_anomalous": False,
            },
            {
                "ref": "TX-CLEAN-105",
                "account_id": "ACC-EXEC-05",
                "amount": decimal.Decimal("840.00"),
                "category": "Telecom",
                "merchant": "Verizon Wireless",
                "time_offset_hours": 52,
                "is_anomalous": False,
            },
            # Another Open Statistical Spike
            {
                "ref": "TX-HARDWARE-808",
                "account_id": "ACC-ENG-02",
                "amount": decimal.Decimal("32400.00"),
                "category": "Hardware Procurement",
                "merchant": "NVIDIA Direct Sales",
                "time_offset_hours": 14,
                "is_anomalous": True,
                "anomaly_type": "STATISTICAL",
                "severity": Severity.HIGH.value,
                "rule_name": "Unusual Spending Spike",
                "details": {
                    "account_30d_avg": "$4,200.00",
                    "std_deviation": "$1,100.00",
                    "z_score": 25.6,
                    "deviation_multiple": "7.7x Historical Average",
                },
                "status": AnomalyStatus.OPEN.value,
                "ai_explanation": {
                    "risk": "HIGH",
                    "explanation": "Out-of-cycle purchase of high-performance GPU workstations for $32,400.00. Baseline departmental average is $4,200.00.",
                    "action": "Confirm procurement requisition was approved by Engineering Director before processing payment gateway batch.",
                },
            },
            # Off-Hours Wire Velocity
            {
                "ref": "TX-WIRE-OFFHRS-01",
                "account_id": "ACC-FIN-04",
                "amount": decimal.Decimal("92500.00"),
                "category": "Wire Transfer",
                "merchant": "Zurich Private Vault Transfer",
                "time_offset_hours": 8,
                "is_anomalous": True,
                "anomaly_type": "RULE",
                "severity": Severity.CRITICAL.value,
                "rule_name": "Off-Hours Bulk Wire Velocity",
                "details": {
                    "initiated_timestamp": "02:44:12 UTC",
                    "rule": "Off-Hours Bulk Wire Velocity",
                    "alert_threshold": "Outside [08:00 - 18:00] window",
                    "amount": "$92,500.00",
                },
                "status": AnomalyStatus.OPEN.value,
                "ai_explanation": {
                    "risk": "CRITICAL",
                    "explanation": "A high-denomination international wire of $92,500.00 was submitted at 02:44 AM local time, violating operational security guardrails for off-hours treasury activity.",
                    "action": "Immediate authentication challenge required. Call authorized treasury signatory via secondary telephone channel.",
                },
            },
        ]

        anomalies_created = 0
        for tx_data in tx_specs:
            tx_time = now - datetime.timedelta(hours=tx_data["time_offset_hours"])

            # Check if transaction exists
            existing_tx = session.execute(
                select(Transaction).where(
                    Transaction.tenant_id == DEFAULT_TENANT_ID,
                    Transaction.transaction_ref == tx_data["ref"]
                )
            ).scalars().first()

            if not existing_tx:
                tx = Transaction(
                    tenant_id=DEFAULT_TENANT_ID,
                    transaction_ref=tx_data["ref"],
                    account_id=tx_data["account_id"],
                    amount=tx_data["amount"],
                    currency="USD",
                    category=tx_data["category"],
                    merchant_name=tx_data["merchant"],
                    metadata_json={"source": "seed_pipeline", "channel": "ERP_GATEWAY"},
                    occurred_at=tx_time,
                )
                session.add(tx)
                session.flush()
            else:
                tx = existing_tx

            # Features
            existing_feat = session.execute(
                select(TransactionFeatures).where(TransactionFeatures.transaction_id == tx.id)
            ).scalars().first()

            if not existing_feat:
                feat = TransactionFeatures(
                    transaction_id=tx.id,
                    account_avg_amount_30d=float(tx.amount) * 0.4,
                    account_std_amount_30d=float(tx.amount) * 0.15,
                    account_txn_count_7d=14,
                    account_txn_count_24h=2,
                    amount_to_avg_ratio=2.5 if tx_data.get("is_anomalous") else 1.0,
                    time_since_last_txn_hours=4.2,
                    is_new_vendor=1 if tx_data.get("is_anomalous") else 0,
                    hour_of_day=tx_time.hour,
                    day_of_week=tx_time.weekday(),
                    amount_log=float(decimal.Decimal(tx.amount).ln() if tx.amount > 0 else 0),
                )
                session.add(feat)

            # Anomaly creation
            if tx_data.get("is_anomalous"):
                existing_anomaly = session.execute(
                    select(Anomaly).where(Anomaly.transaction_id == tx.id)
                ).scalars().first()

                if not existing_anomaly:
                    rule_obj = rules_by_name.get(tx_data.get("rule_name")) if tx_data.get("rule_name") else None
                    anomaly = Anomaly(
                        tenant_id=DEFAULT_TENANT_ID,
                        transaction_id=tx.id,
                        rule_id=rule_obj.id if rule_obj else None,
                        account_id=tx.account_id,
                        severity=tx_data["severity"],
                        detection_method=tx_data["anomaly_type"],
                        status=tx_data["status"],
                        details=tx_data["details"],
                        detected_at=tx_time + datetime.timedelta(seconds=45),
                    )
                    session.add(anomaly)
                    session.flush()
                    anomalies_created += 1

                    # AI Explanation
                    if "ai_explanation" in tx_data:
                        exp_spec = tx_data["ai_explanation"]
                        cache_key = hashlib.sha256(f"{anomaly.id}-ai-narrative".encode()).hexdigest()[:32]
                        explanation = AnomalyExplanation(
                            anomaly_id=anomaly.id,
                            cache_key=cache_key,
                            explanation_text=exp_spec["explanation"],
                            risk_assessment=exp_spec["risk"],
                            recommended_action=exp_spec["action"],
                            provider="google-vertex-ai",
                            model="gemini-1.5-pro",
                            prompt_tokens=420,
                            completion_tokens=145,
                            estimated_cost_usd=0.0012,
                            generation_duration_ms=480.5,
                        )
                        session.add(explanation)

                    # Feedback if present
                    if "feedback" in tx_data:
                        fb_spec = tx_data["feedback"]
                        fb = AnomalyFeedback(
                            anomaly_id=anomaly.id,
                            decision=fb_spec["decision"],
                            reviewer=fb_spec["reviewer"],
                            notes=fb_spec["notes"],
                            created_at=tx_time + datetime.timedelta(hours=1),
                        )
                        session.add(fb)

        session.flush()
        print(f"   -> Transactions & {anomalies_created} new Anomalies seeded with AI narratives and audit reviews.")

        # ---------------------------------------------------------------------
        # 4. Webhook Subscriptions Seeding
        # ---------------------------------------------------------------------
        print("4. Seeding Webhook Integrations...")
        demo_webhooks = [
            {
                "url": "https://hooks.slack.com/services/T0123/B0456/sec-ops-channel",
                "description": "Slack Security & Fraud Operations Real-Time Channel",
                "event_types": ["ANOMALY_DETECTED", "ANOMALY_CONFIRMED"],
                "is_active": True,
                "failure_count": 0,
                "last_delivery_status": 200,
                "last_delivery_at": now - datetime.timedelta(minutes=14),
            },
            {
                "url": "https://events.pagerduty.com/v2/enqueue",
                "description": "PagerDuty High-Severity Threat Incident Escalation",
                "event_types": ["ANOMALY_DETECTED"],
                "is_active": True,
                "failure_count": 0,
                "last_delivery_status": 200,
                "last_delivery_at": now - datetime.timedelta(hours=2),
            },
            {
                "url": "https://splunk-hec.corp.internal/services/collector/raw",
                "description": "Enterprise Splunk SIEM Financial Audit Log Pipeline",
                "event_types": ["ANOMALY_DETECTED", "ANOMALY_CONFIRMED", "ANOMALY_DISMISSED"],
                "is_active": True,
                "failure_count": 0,
                "last_delivery_status": 200,
                "last_delivery_at": now - datetime.timedelta(minutes=45),
            },
            {
                "url": "https://outlook.office.com/webhook/finance-audit-board",
                "description": "Microsoft Teams Executive Audit Feed",
                "event_types": ["ANOMALY_CONFIRMED"],
                "is_active": False,
                "failure_count": 0,
                "last_delivery_status": None,
                "last_delivery_at": None,
            },
        ]

        for w_spec in demo_webhooks:
            existing_wh = session.execute(
                select(WebhookSubscription).where(
                    WebhookSubscription.tenant_id == DEFAULT_TENANT_ID,
                    WebhookSubscription.url == w_spec["url"]
                )
            ).scalars().first()

            if not existing_wh:
                wh = WebhookSubscription(
                    tenant_id=DEFAULT_TENANT_ID,
                    url=w_spec["url"],
                    description=w_spec["description"],
                    event_types=w_spec["event_types"],
                    is_active=w_spec["is_active"],
                    failure_count=w_spec["failure_count"],
                    last_delivery_status=w_spec["last_delivery_status"],
                    last_delivery_at=w_spec["last_delivery_at"],
                )
                session.add(wh)

        session.flush()
        print("   -> Webhook subscriptions seeded.")

        # ---------------------------------------------------------------------
        # 5. Background Jobs & Audit Tasks Seeding
        # ---------------------------------------------------------------------
        print("5. Seeding Background Jobs & Operations History...")
        demo_jobs = [
            {
                "job_type": JobType.CSV_UPLOAD.value,
                "status": JobStatus.COMPLETED.value,
                "progress_pct": 100,
                "result_summary": {
                    "total_records": 15420,
                    "anomalies_detected": 14,
                    "processing_time_sec": 4.2,
                    "status": "Import Verified & Indexed",
                    "file_name": "Q3_Enterprise_Ledger_Reconciliation.csv",
                },
                "error_message": None,
                "time_offset_hours": 1,
            },
            {
                "job_type": JobType.HISTORICAL_REEVALUATION.value,
                "status": JobStatus.COMPLETED.value,
                "progress_pct": 100,
                "result_summary": {
                    "records_evaluated": 28400,
                    "rules_applied": 6,
                    "new_threats_identified": 8,
                    "f1_score": 0.962,
                    "drift_status": "Optimal Baseline (0.012 drift)",
                },
                "error_message": None,
                "time_offset_hours": 5,
            },
            {
                "job_type": JobType.HISTORICAL_REEVALUATION.value,
                "status": JobStatus.PROCESSING.value,
                "progress_pct": 74,
                "result_summary": {
                    "current_stage": "Cross-verifying Vendor Contract Clauses",
                    "records_processed": 18200,
                    "total_records": 24500,
                },
                "error_message": None,
                "time_offset_hours": 0.2,
            },
            {
                "job_type": JobType.CSV_UPLOAD.value,
                "status": JobStatus.FAILED.value,
                "progress_pct": 42,
                "result_summary": {
                    "records_parsed": 1200,
                    "error_stage": "SFTP Gateway Ingestion",
                },
                "error_message": "Remote SFTP Gateway Timeout: Connection severed by banking host after 30s.",
                "time_offset_hours": 16,
            },
        ]

        for j_spec in demo_jobs:
            created_dt = now - datetime.timedelta(hours=j_spec["time_offset_hours"])
            completed_dt = (created_dt + datetime.timedelta(minutes=3)) if j_spec["status"] == JobStatus.COMPLETED.value else None

            existing_j = session.execute(
                select(Job).where(
                    Job.tenant_id == DEFAULT_TENANT_ID,
                    Job.job_type == j_spec["job_type"],
                    Job.status == j_spec["status"],
                    Job.progress_pct == j_spec["progress_pct"],
                )
            ).scalars().first()

            if not existing_j:
                job = Job(
                    tenant_id=DEFAULT_TENANT_ID,
                    job_type=j_spec["job_type"],
                    status=j_spec["status"],
                    progress_pct=j_spec["progress_pct"],
                    result_summary=j_spec["result_summary"],
                    error_message=j_spec["error_message"],
                    created_at=created_dt,
                    updated_at=created_dt + datetime.timedelta(seconds=30),
                    completed_at=completed_dt,
                )
                session.add(job)

        session.commit()
        print("   -> Jobs and background audit tasks seeded.")

        print("=== Seeding Successfully Completed! ===")

    except Exception as exc:
        session.rollback()
        print(f"ERROR during seeding: {exc}")
        raise
    finally:
        session.close()


if __name__ == "__main__":
    seed_demo_data()
