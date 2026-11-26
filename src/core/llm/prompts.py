from __future__ import annotations

import json
from typing import Any

SYSTEM_ANALYST_PROMPT = """You are a Principal Financial Fraud Investigator and Internal Auditor.
Your task is to analyze flagged anomalous transactions and provide concise, rigorous,
and professional risk explanations for human compliance officers.

You must always return your judgment strictly adhering to the following JSON structure:
{
  "explanation_text": "<1-2 clear, professional sentences explaining why transaction is anomalous>",
  "risk_assessment": "<CRITICAL | HIGH | MEDIUM | LOW>",
  "recommended_action": "<Concrete operational instruction for investigator, e.g. 'Hold payment'>"
}

Keep explanations clear, factual, and devoid of unnecessary filler or disclaimers."""


def format_anomaly_prompt(
    anomaly: dict[str, Any],
    transaction: dict[str, Any],
    context: dict[str, Any] | None = None,
) -> str:
    """Formats anomaly and transaction metadata into a structured analyst prompt."""
    method = anomaly.get("detection_method", "RULE")
    severity = anomaly.get("severity", "MEDIUM")
    details = anomaly.get("details") or {}

    txn_ref = transaction.get("transaction_ref", "UNKNOWN")
    account_id = transaction.get("account_id", "UNKNOWN")
    amount = transaction.get("amount", "0.00")
    currency = transaction.get("currency", "USD")
    category = transaction.get("category", "GENERAL")
    merchant = transaction.get("merchant_name") or "Not Specified"
    occurred_at = transaction.get("occurred_at", "UNKNOWN")
    meta = transaction.get("metadata") or transaction.get("metadata_json") or {}

    prompt_lines = [
        f"### ANOMALY INVESTIGATION DOSSIER: {txn_ref}",
        "",
        "#### Transaction Metadata:",
        f"- Account ID: {account_id}",
        f"- Amount: {amount} {currency}",
        f"- Category: {category}",
        f"- Merchant / Vendor: {merchant}",
        f"- Timestamp: {occurred_at}",
    ]

    if meta:
        prompt_lines.append(f"- Transaction Metadata: {json.dumps(meta, default=str)}")

    prompt_lines.extend(
        [
            "",
            "#### Flagged Detection Context:",
            f"- Detection Method: {method}",
            f"- Platform Severity: {severity}",
        ]
    )

    if anomaly.get("rule_name"):
        prompt_lines.append(f"- Triggering Rule Name: {anomaly['rule_name']}")

    # Add detection-specific violation breakdown
    if method == "CONTRACT":
        clause_type = details.get("clause_type", details.get("violation", "UNKNOWN"))
        prompt_lines.append(f"- Contract Clause Violated: {clause_type}")
        if "contract_name" in details:
            prompt_lines.append(f"- Contract Agreement: {details['contract_name']}")
        if "limit_value" in details or "clause_limit" in details:
            limit = details.get("limit_value") or details.get("clause_limit")
            prompt_lines.append(f"- Contract Limit Ceiling: {limit}")
        if "unit_price" in details:
            prompt_lines.append(f"- Invoiced Unit Price: {details['unit_price']}")

    elif method == "STATISTICAL":
        prompt_lines.append("- Statistical Distribution Violation:")
        if "z_score" in details:
            prompt_lines.append(f"  * Calculated Z-Score: {details['z_score']}")
        if "historical_mean" in details:
            prompt_lines.append(f"  * Account Historical Mean (μ): {details['historical_mean']}")
        if "historical_std" in details:
            prompt_lines.append(f"  * Account Historical Std Dev (σ): {details['historical_std']}")
        if "sample_count" in details:
            prompt_lines.append(f"  * Baseline Sample Size: {details['sample_count']}")

    elif method == "ML":
        prompt_lines.append("- Machine Learning Unsupervised Outlier:")
        if "anomaly_score" in details:
            prompt_lines.append(f"  * Isolation Forest Anomaly Score: {details['anomaly_score']}")
        if "features" in details:
            prompt_lines.append(f"  * Key Extracted Features: {json.dumps(details['features'])}")

    elif method == "RULE":
        rule_type = details.get("rule_type", "THRESHOLD")
        prompt_lines.append(f"- Deterministic Rule Type: {rule_type}")
        if rule_type == "DUPLICATE":
            prompt_lines.append(
                f"  * Duplicate Reference: {details.get('matched_transaction_ref')}"
            )
            prompt_lines.append(f"  * Time Window: {details.get('window_minutes', 10)} minutes")
        elif rule_type == "THRESHOLD":
            prompt_lines.append(f"  * Configured Threshold: {details.get('max_amount')}")

    if context:
        prompt_lines.extend(
            [
                "",
                "#### Supplementary Audit Context:",
                json.dumps(context, default=str, indent=2),
            ]
        )

    prompt_lines.extend(
        [
            "",
            "Analyze the above financial context and return response in the required JSON format.",
        ]
    )

    return "\n".join(prompt_lines)
