<p align="center">
  <h1 align="center">🛡️ AnomalyEngine</h1>
  <p align="center">
    <strong>Enterprise Multi-Tier Financial Fraud & Risk Detection Platform</strong>
  </p>
  <p align="center">
    <em>Sub-15ms real-time transaction screening pairing deterministic compliance rules, vendor contract clause validation, rolling statistical baselines, Isolation Forest machine learning, and autonomous GenAI explainability.</em>
  </p>
  <p align="center">
    <a href="https://anomaly-engine-lokesh.vercel.app"><img src="https://img.shields.io/badge/Vercel-Live%20Production-000000?style=for-the-badge&logo=vercel&logoColor=white" alt="Vercel Live" /></a>
    <img src="https://img.shields.io/badge/Latency%20P99-%3C%2015ms-00C7B7?style=for-the-badge&logo=speedtest&logoColor=white" alt="Sub-15ms P99" />
    <img src="https://img.shields.io/badge/Python-3.12%20%7C%20FastAPI-3776AB?style=for-the-badge&logo=python&logoColor=white" alt="Python FastAPI" />
    <img src="https://img.shields.io/badge/Frontend-React%2018%20%7C%20Vite-61DAFB?style=for-the-badge&logo=react&logoColor=black" alt="React 18" />
    <img src="https://img.shields.io/badge/ML%20Engine-Isolation%20Forest%201.4MB-F7931E?style=for-the-badge&logo=scikitlearn&logoColor=white" alt="Scikit-Learn ML" />
    <img src="https://img.shields.io/badge/Tests-174%2F174%20Passing-brightgreen?style=for-the-badge&logo=pytest&logoColor=white" alt="174 Tests Passing" />
  </p>
</p>

---

## 🏛️ System Architecture Blueprint

<p align="center">
  <img src="docs/anomaly_engine_architecture.jpg" alt="Anomaly Engine System Architecture" width="100%" style="border-radius: 12px; box-shadow: 0 8px 30px rgba(0,0,0,0.4);" />
</p>

> 💡 **Interactive Architecture Viewer**: Launch the standalone [Interactive Architecture Blueprint](docs/architecture_detailed_diagram.html) to inspect detailed telemetry flows, component specifications, and sub-millisecond execution timings.

---

## 📋 Table of Contents

- [Executive Summary](#-executive-summary)
- [Multi-Tier Detection Pipeline](#-multi-tier-detection-pipeline)
- [Architecture & Serverless Deployment Notes](#-architecture--serverless-deployment-notes)
- [Performance Benchmarks & SLA](#-performance-benchmarks--sla)
- [Explainability & Compliance Dossiers (XAI)](#-explainability--compliance-dossiers-xai)
- [Interactive Workbench Features](#-interactive-workbench-features)
- [Local Development & Verification](#-local-development--testing)
- [License](#-license)

---

## 💼 Executive Summary

High-throughput financial ledgers, corporate treasury systems, and digital payment rails process millions of transactions daily. Traditional fraud detection systems present severe operational compromises:
- **Rule-based legacy engines** drown risk teams in false positives and fail to detect subtle multivariate fraud vectors.
- **Deep learning black-boxes** introduce unacceptable latency (>200ms), fail cold-start serverless constraints, and hallucinate or lack audit defensibility before financial regulators.

**AnomalyEngine** solves this with an architectural **Defense-in-Depth Pipeline**:
1. **Deterministic Speed (< 2ms)**: Rigid business rules, sanctioned entity blacklists, and velocity checks filter 95% of standard transactions instantly with zero hallucination.
2. **Contract Intelligence (< 5ms)**: Evaluates dynamic vendor agreements, payment terms (Net-30/60), and line-item SLA tolerances.
3. **Statistical Deviation (< 10ms)**: Computes real-time Z-score rolling baselines using Welford's algorithm to spot spending spikes.
4. **Machine Learning (< 15ms)**: Unsupervised Isolation Forest detects high-dimensional anomalies that evade threshold rules.
5. **Human-in-the-Loop Explainability**: Asynchronously synthesizes audit dossiers with GenAI, delivering clear root-cause evidence citations for compliance officers.

---

## 🛡️ Multi-Tier Detection Pipeline

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                       Incoming Transaction Payload                          │
└──────────────────────────────────────┬──────────────────────────────────────┘
                                       │
                                       ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│ Tier 0: Semantic Pre-Filter (< 20ms)                                        │
│ • Intent evaluation & merchant category classification                      │
│ • Serverless Cloud Note: Runs in high-speed API mock mode on Vercel          │
└──────────────────────────────────────┬──────────────────────────────────────┘
                                       │
                                       ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│ Tier 1: Deterministic Compliance Rules (< 2ms)                              │
│ • Hard threshold breaches • Rapid velocity spikes • Exact duplicate checks  │
│ • Zero generative math — 100% deterministic Python AST rules                │
└──────────────────────────────────────┬──────────────────────────────────────┘
                                       │
                                       ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│ Tier 1b: Vendor Contract Clause Engine (< 5ms)                              │
│ • Contractual SLA tolerances • Early payment discounts • Margin violations   │
└──────────────────────────────────────┬──────────────────────────────────────┘
                                       │
                                       ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│ Tier 2: Statistical Baseline Engine (< 10ms)                                │
│ • Rolling historical metrics via Welford's algorithm                        │
│ • Dynamic Z-score thresholding per merchant and account                     │
└──────────────────────────────────────┬──────────────────────────────────────┘
                                       │
                                       ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│ Tier 3: Isolation Forest ML Engine (< 15ms)                                 │
│ • Unsupervised tree-based anomaly scoring on multivariate feature vectors    │
│ • Pre-compiled 1.4MB Joblib artifact (low RAM footprint)                    │
└──────────────────────────────────────┬──────────────────────────────────────┘
                                       │
                                       ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│ Tier 4 & Explainability: Active Learning & XAI Dossier                      │
│ • Human-in-the-loop analyst triage feedback loop                            │
│ • Autonomous GenAI evidence synthesis for regulatory audit compliance       │
└─────────────────────────────────────────────────────────────────────────────┘
```

---

## ☁️ Architecture & Serverless Deployment Notes

### The Laya Model & Serverless Cloud Execution
The architecture includes support for **Laya** (an 842 MB ModernBERT-derived neural decision pre-filter). When deploying to serverless environments (e.g., Vercel Functions):
- **Serverless Constraints**: Serverless sandboxes enforce read-only filesystems (preventing on-the-fly model downloads), 15–30s execution timeouts, and strict 1–2 GB RAM ceilings.
- **Architectural Solution**:
  - In local and dedicated GPU environments (Docker / Kubernetes / Modal), Laya executes locally with full `.safetensors` model weights.
  - In **serverless cloud deployments (such as Vercel)**, the engine gracefully operates in **high-speed mock API mode** (`JEV_ENGINE_TYPE="mock"`, `LAYA_AUTO_DOWNLOAD=False`).
  - **Tiers 1, 1b, 2, and 3 (Isolation Forest ML)**, along with real-time analytics and LLM explainability, execute **100% live** within standard serverless limits with sub-15ms P99 latency.

---

## ⚡ Performance Benchmarks & SLA

| Detection Tier | Technology Stack | Latency SLA (P99) | Evaluation Complexity |
|---|---|:---:|---|
| **Tier 0: Semantic Filter** | Laya / Mock API | `< 20ms` | High-dimensional embedding |
| **Tier 1: Deterministic Rules** | Python AST Math | `< 2ms` | $O(1)$ Hash table / limits |
| **Tier 1b: Vendor Clauses** | Contract Engine | `< 5ms` | $O(K)$ Active clauses |
| **Tier 2: Statistical Baseline** | Redis Sliding Windows | `< 10ms` | $O(N)$ Welford Z-score |
| **Tier 3: Isolation Forest** | Scikit-Learn (1.4MB) | `< 15ms` | $O(T \cdot \log D)$ Decision trees |
| **Complete End-to-End** | Multi-Tier Pipeline | **`< 15ms`** | **Deterministic + ML Hybrid** |

---

## 🔍 Explainability & Compliance Dossiers (XAI)

Black-box machine learning predictions fail regulatory audits (SEC, FINRA, GDPR). AnomalyEngine includes an autonomous explainability subsystem:
- **Root-Cause Attribution**: Isolates the exact feature dimensions contributing to the anomaly score (e.g., +4.2 standard deviation in amount, 300% frequency velocity increase).
- **Primary Source Citations**: Links directly to raw ledger events and contract clauses.
- **Remediation Directives**: Proposes immediate risk mitigation (e.g., hold payout, request vendor verification, adjust rolling credit limit).

---

## 🖥️ Interactive Workbench Features

1. **Executive Dashboard**: Real-time KPI summaries, 7-day anomaly volume velocity, and tier detection breakdowns.
2. **Transaction Explorer**: Search, inspect, and filter historical transactions with direct CSV bulk ingestion.
3. **Triage Review Queue**: Human-in-the-loop analyst workflow to confirm genuine anomalies or dismiss false positives.
4. **Rules & Contracts Studio**: Low-code creation and tuning of deterministic velocity, duplicate, and contract clause policies.
5. **Model Operations**: Supervised feedback re-training and feature attribution introspection.
6. **Compliance Reporting**: 1-click audit extract export and precision/recall drift tracking.

---

## 🧪 Local Development & Testing

```bash
# Clone repository
git clone https://github.com/lokesh-repaka/anomaly-engine.git
cd anomaly-engine

# Backend environment setup
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# Run automated test suites (174 tests, 100% passing)
pytest tests/ -v

# Frontend development server
cd frontend
npm install
npm run dev
```

---

## 📄 License

Licensed under the [Apache License 2.0](LICENSE). Engineered with pride by **Lokesh Repaka**.
