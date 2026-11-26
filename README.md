<p align="center">
  <h1 align="center">🛡️ AnomalyEngine</h1>
  <p align="center">
    <strong>Open-Source Multi-Tier Financial Transaction Anomaly Detection Platform</strong>
  </p>
  <p align="center">
    <em>Production-ready detection engine with pluggable semantic pre-filters, deterministic rules, statistical baselines, unsupervised ML, and active learning from analyst triage decisions.</em>
  </p>
  <p align="center">
    <img src="https://img.shields.io/badge/version-1.0.0-blue?style=flat-square" alt="Version 1.0.0" />
    <img src="https://img.shields.io/badge/license-Apache%202.0-green?style=flat-square" alt="Apache 2.0" />
    <img src="https://img.shields.io/badge/python-%3E%3D3.11-3776AB?style=flat-square&logo=python&logoColor=white" alt="Python ≥3.11" />
    <img src="https://img.shields.io/badge/framework-FastAPI-009688?style=flat-square&logo=fastapi&logoColor=white" alt="FastAPI" />
    <img src="https://img.shields.io/badge/frontend-React%2019%20%7C%20TypeScript-61DAFB?style=flat-square&logo=react&logoColor=black" alt="React 19" />
    <img src="https://img.shields.io/badge/database-PostgreSQL%2016-4169E1?style=flat-square&logo=postgresql&logoColor=white" alt="PostgreSQL 16" />
    <img src="https://img.shields.io/badge/tests-170%2B%20passing-brightgreen?style=flat-square" alt="170+ Tests Passing" />
  </p>
</p>

---

## 📋 Table of Contents

- [Overview](#-overview)
- [Detection Pipeline Tiers](#-detection-pipeline-tiers)
- [Quick Start](#-quick-start)
- [System Architecture](#-system-architecture)
- [Interactive Dashboard](#-interactive-dashboard)
- [API Reference](#-api-reference)
- [Pluggable Decision Engine (Jev)](#-pluggable-decision-engine-tier-0)
- [Active Learning Loop](#-active-learning-loop-tier-4)
- [Configuration](#%EF%B8%8F-configuration)
- [Development & Testing](#-development--testing)
- [Contributing & License](#-contributing--license)

---

## 🔍 Overview

**AnomalyEngine** is an open-source platform for detecting suspicious financial transactions in real time. It balances high throughput with intelligent detection by cascading through multiple evaluation tiers:

1. **Fast-path pre-filters** catch obvious micro-transactions or blatant threat keywords in microseconds.
2. **Deterministic rules and contract terms** enforce rigid compliance bounds (thresholds, duplicate windows, vendor ceilings).
3. **Statistical baselines** track historical spending deviations per account.
4. **Machine learning models** detect complex multidimensional outliers without explicit rules.
5. **Active feedback learning** calibrates models continuously based on confirmed or dismissed analyst reviews.

Every metric in the dashboard originates from real database transactions and triage reviews—no simulated telemetry, fabricated graphs, or marketing claims.

---

## 🎯 Detection Pipeline Tiers

Transactions flow sequentially through the pipeline, recording anomalies at each triggered tier:

```
Transaction Ingestion
         │
         ▼
┌──────────────────┐
│ Tier 0: Semantic │──(Fast Pass: Confident Normal)──► [Skip Remaining Tiers]
│ Decision Engine  │──(Semantic Flag)───────────────► Anomaly [JEV]
└────────┬─────────┘
         │ (Pass to Pipeline)
         ▼
┌──────────────────┐
│  Tier 1: Rules   │──(Threshold / Duplicate / Velocity)──► Anomaly [RULE]
└────────┬─────────┘
         ▼
┌──────────────────┐
│ Tier 1b: Contract│──(Max Price / Discount / Ceilings)──► Anomaly [CONTRACT]
└────────┬─────────┘
         ▼
┌──────────────────┐
│ Tier 2: Stats    │──(Z-Score > 3.0 on 7d/30d)─────────► Anomaly [STATISTICAL]
└────────┬─────────┘
         ▼
┌──────────────────┐
│ Feature Vector   │  (10 behavioral tabular features extracted)
└────────┬─────────┘
         ▼
┌──────────────────┐
│ Tier 3: ML       │──(Isolation Forest Unsupervised)──► Anomaly [ML]
└────────┬─────────┘
         ▼
┌──────────────────┐
│ Tier 4: Feedback │──(Logistic Regression on Triage)──► Anomaly [SUPERVISED]
└──────────────────┘
```

| Tier | Name | Detection Method | Description |
|:---:|---|---|---|
| **0** | Semantic Decision Engine | `JEV` | Optional pluggable pre-filter (Jev tiny model or Mock) for rapid semantic classification. Fast-passes routine micro-transactions. |
| **1** | Deterministic Rules | `RULE` | Threshold, 15-minute duplicate traps, and sliding-window frequency velocity rules. |
| **1b** | Vendor Contracts | `CONTRACT` | Validates transaction amounts and item pricing against pre-negotiated master vendor agreement clauses. |
| **2** | Statistical Baselines | `STATISTICAL` | Rolling Z-score deviation against account historical mean and standard deviation. |
| **3** | Unsupervised ML | `ML` | Isolation Forest trained on 10 tabular transaction features (spend ratios, velocity counts, vendor novelty). |
| **4** | Supervised ML | `SUPERVISED_FEEDBACK` | Logistic regression trained on human analyst review decisions (`CONFIRMED` vs `DISMISSED`). |
| **5** | AI Explanations | — | Natural language incident summaries via Google Gemini or OpenAI with deterministic response caching. |

---

## 🚀 Quick Start

### 1. Launch with Docker Compose

Run the full stack (PostgreSQL 16, Redis 7, FastAPI Engine, and React Dashboard) with one command:

```bash
# Clone the repository
git clone https://github.com/your-org/anomaly-engine.git
cd anomaly-engine

# Start all containers
docker compose up -d
```

### 2. Seed Starter Data

Populate default detection rules, sample vendor contracts, and realistic transactions:

```bash
# Seed starter data
docker compose exec backend python -m scripts.seed_data --count 50

# Or if running locally:
make seed
```

### 3. Open the Dashboard

- **Web Dashboard**: [http://localhost:5173](http://localhost:5173) (or [http://localhost:80](http://localhost:80))
- **Interactive Swagger Docs**: [http://localhost:8000/docs](http://localhost:8000/docs)
- **ReDoc API Reference**: [http://localhost:8000/redoc](http://localhost:8000/redoc)
- **Health Check**: [http://localhost:8000/health](http://localhost:8000/health)

---

## 🏗️ System Architecture

```
                    ┌───────────────────────────┐
                    │      React Dashboard      │
                    │   (Vite + TypeScript)     │
                    └─────────────┬─────────────┘
                                  │ HTTP / REST
                                  ▼
                    ┌───────────────────────────┐
                    │      FastAPI Backend      │
                    │  (Pydantic + SQLAlchemy)  │
                    └─────────────┬─────────────┘
                                  │
         ┌────────────────────────┼────────────────────────┐
         ▼                        ▼                        ▼
┌─────────────────┐      ┌─────────────────┐      ┌─────────────────┐
│  PostgreSQL 16  │      │     Redis 7     │      │ Decision Engine │
│ Transactions,   │      │ Sliding-Window  │      │ Pluggable Tier 0│
│ Rules, Triage   │      │ Rate Limiting   │      │ (Jev / Mock)    │
└─────────────────┘      └─────────────────┘      └─────────────────┘
```

---

## 💻 Interactive Dashboard

The dashboard provides a focused interface structured around real operational workflows:

- **Dashboard**: High-level counts, 7-day anomaly volume timeline, detection method breakdown, and recent flagged events.
- **Transactions**: Search, filter, and inspect raw transactions with direct CSV upload.
- **Anomalies**: Triage queue for compliance officers to confirm genuine risks or dismiss false positives.
- **Rules & Contracts**: Create and edit threshold, duplicate, and velocity rules, with a dedicated tab for vendor SLA contracts.
- **Models**: Calibrate the Tier 4 supervised feedback model and review Isolation Forest feature attribution.
- **Reports**: Download CSV audit extracts and evaluate rule precision benchmarks based on human review history.
- **Settings**: System health check, active pipeline tier inventory, session credentials, and API docs.

---

## 🔌 Pluggable Decision Engine (Tier 0)

AnomalyEngine includes a clean abstraction for semantic decision models (`BaseDecisionEngine`):

```python
from src.decision.base import BaseDecisionEngine
from src.decision.schemas import DecisionAction, DecisionResult

class CustomEngine(BaseDecisionEngine):
    def evaluate(self, transaction: dict) -> DecisionResult:
        if transaction.get("amount", 0) < 5.0:
            return DecisionResult(
                action=DecisionAction.APPROVE,
                confidence=0.99,
                reasoning="Micro-transaction fast pass",
                model_name="custom-v1",
            )
        return DecisionResult(
            action=DecisionAction.PASS_TO_PIPELINE,
            confidence=0.5,
            model_name="custom-v1",
        )
```

Enable via `.env`:
```env
JEV_ENABLED=true
JEV_CONFIDENCE_THRESHOLD=0.85
```

---

## 🔄 Active Learning Loop (Tier 4)

1. Transaction triggers a rule or statistical outlier.
2. Compliance reviewer opens **Anomalies** and reviews the incident:
   - **Confirm**: Confirmed financial anomaly / policy violation.
   - **Dismiss**: Legitimate business transaction / false positive.
3. Once 10+ reviews are recorded, navigate to **Models** and click **Train Supervised Model** (or `POST /api/v1/ml/train-feedback`).
4. The system trains a logistic regression classifier on the 10-dimensional tabular feature vectors.
5. Subsequent transactions are evaluated by Tier 4, flagging patterns matching previous confirmed incidents.

---

## ⚙️ Configuration

Copy `.env.example` to `.env` and customize:

| Variable | Default | Description |
|---|---|---|
| `APP_ENV` | `development` | Environment mode (`development`, `staging`, `production`) |
| `DATABASE_URL` | `postgresql+psycopg2://...` | PostgreSQL connection string |
| `REDIS_ENABLED` | `false` | Enable Redis for rate limiting |
| `ML_DETECTION_ENABLED` | `true` | Enable Tier 3 Isolation Forest |
| `JEV_ENABLED` | `false` | Enable Tier 0 Decision Engine |
| `JEV_CONFIDENCE_THRESHOLD` | `0.85` | Confidence required for fast-pass approval |
| `API_AUTH_ENABLED` | `false` | Enforce API key verification on requests |
| `RBAC_ENABLED` | `false` | Enforce JWT token role-based access control |

---

## 🧪 Development & Testing

```bash
# Run unit & integration test suite (170+ tests)
make test

# Run code style & linting
make lint
make format
make typecheck

# Build frontend production bundle
make frontend-build

# Run full local CI verification
make ci
```

---

## 🤝 Contributing & License

Contributions are welcome! Please review [CONTRIBUTING.md](CONTRIBUTING.md) for local development setup, code standards, and PR guidelines.

This project is licensed under the **Apache License 2.0**. See the [LICENSE](LICENSE) file for details.
