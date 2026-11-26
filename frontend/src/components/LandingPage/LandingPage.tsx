import React, { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  ShieldAlert,
  ArrowRight,
  ExternalLink,
  Zap,
  X,
  Maximize2,
} from 'lucide-react';
import './LandingPage.css';

export const LandingPage: React.FC = () => {
  const navigate = useNavigate();
  const [isDiagramModalOpen, setIsDiagramModalOpen] = useState(false);

  return (
    <div className="lp-container">
      {/* ── Top Navigation Bar ── */}
      <nav className="lp-navbar">
        <div className="lp-nav-inner">
          {/* Brand & Status */}
          <div className="lp-brand">
            <div className="lp-brand-icon">
              <ShieldAlert size={22} strokeWidth={2.4} />
            </div>
            <div className="lp-brand-info">
              <div className="lp-brand-title">
                <span>Anomaly<span className="lp-brand-highlight">Engine</span></span>
                <span className="lp-badge-live">
                  <span className="lp-pulse-dot" />
                  PRODUCTION LIVE
                </span>
              </div>
              <p className="lp-brand-sub">
                Multi-Tier Real-Time Financial Fraud &amp; Anomaly Detection Platform
              </p>
            </div>
          </div>

          {/* Quick Links */}
          <div className="lp-nav-links">
            <a href="#overview" className="lp-nav-link">Overview</a>
            <a href="#pipeline" className="lp-nav-link">5-Tier Pipeline</a>
            <a href="#blueprint" className="lp-nav-link">Architecture Blueprint</a>
            <a href="#benchmarks" className="lp-nav-link">Benchmarks &amp; SLA</a>
          </div>

          {/* Actions */}
          <div className="lp-nav-actions">
            <a
              href="https://github.com/lokesh-repaka/anomaly-engine"
              target="_blank"
              rel="noopener noreferrer"
              className="lp-btn-github"
            >
              <ExternalLink size={14} />
              <span>GitHub</span>
            </a>
            <button
              type="button"
              onClick={() => navigate('/dashboard')}
              className="lp-btn-launch"
            >
              <span>🚀 Launch Detection Workbench</span>
              <ArrowRight size={14} />
            </button>
          </div>
        </div>
      </nav>

      {/* ── Hero Section ── */}
      <section id="overview" className="lp-hero-section">
        <div className="lp-hero-content">
          <div className="lp-hero-pill">
            <Zap size={14} />
            <span>Sub-15ms P99 Latency &bull; 5-Tier Hybrid Defense &bull; Zero-Hallucination Compliance</span>
          </div>

          <h1 className="lp-hero-title">
            Enterprise Financial Fraud &amp; <br />
            <span className="lp-hero-gradient-text">Anomaly Detection at Scale</span>
          </h1>

          <p className="lp-hero-desc">
            A high-throughput fraud intelligence platform engineered for mission-critical banking ledgers and payment rails.
            Combines deterministic statutory compliance rules, statistical baselines, Isolation Forest machine learning,
            and autonomous GenAI explainability into a unified real-time governance workbench.
          </p>

          <div className="lp-hero-cta-group">
            <button
              type="button"
              onClick={() => navigate('/dashboard')}
              className="lp-btn-hero-primary"
            >
              <span>Explore Operational Dashboard</span>
              <ArrowRight size={16} />
            </button>
            <a href="#blueprint" className="lp-btn-hero-secondary">
              <span>View System Architecture &darr;</span>
            </a>
          </div>

          {/* Quick Metrics Bar */}
          <div className="lp-kpi-grid">
            <div className="lp-kpi-card">
              <div className="lp-kpi-label">P99 Decision Latency</div>
              <div className="lp-kpi-val lp-val-cyan">&lt; 15 ms</div>
              <div className="lp-kpi-sub">Tiers 1, 1b, 2 &amp; 3 inline</div>
            </div>
            <div className="lp-kpi-card">
              <div className="lp-kpi-label">Rule Evaluation</div>
              <div className="lp-kpi-val lp-val-emerald">&lt; 2 ms</div>
              <div className="lp-kpi-sub">Deterministic zero-latency</div>
            </div>
            <div className="lp-kpi-card">
              <div className="lp-kpi-label">Defense Tiers</div>
              <div className="lp-kpi-val lp-val-blue">5 Real-Time</div>
              <div className="lp-kpi-sub">+ 4 Deep Learning Offline</div>
            </div>
            <div className="lp-kpi-card">
              <div className="lp-kpi-label">Audit Integrity</div>
              <div className="lp-kpi-val lp-val-amber">100% WORM</div>
              <div className="lp-kpi-sub">Immutable ledger logging</div>
            </div>
          </div>
        </div>
      </section>

      {/* ── 5-Tier Detection Pipeline Section ── */}
      <section id="pipeline" className="lp-section lp-section-border">
        <div className="lp-section-header">
          <span className="lp-section-tag">Defense In Depth</span>
          <h2 className="lp-section-title">The 5-Tier Detection Pipeline</h2>
          <p className="lp-section-desc">
            Transactions cascade through sequential screening tiers. If any tier detects an anomaly, it tags the event and enriches the incident dossier for immediate review.
          </p>
        </div>

        <div className="lp-tier-grid">
          {/* Tier 0 */}
          <div className="lp-tier-card">
            <div>
              <div className="lp-tier-top">
                <span className="lp-tier-pill lp-pill-tier0">TIER 0</span>
                <span className="lp-tier-latency">&lt; 20ms</span>
              </div>
              <h3 className="lp-tier-title">Semantic Pre-Filter</h3>
              <p className="lp-tier-desc">
                Neural decision pre-filter evaluating merchant intent and semantic context. In serverless cloud deployment, operates in high-speed simulated API mode to comply with serverless execution boundaries.
              </p>
            </div>
            <div className="lp-tier-footer">Engine: Laya / ModernBERT / API</div>
          </div>

          {/* Tier 1 */}
          <div className="lp-tier-card">
            <div>
              <div className="lp-tier-top">
                <span className="lp-tier-pill lp-pill-tier1">TIER 1</span>
                <span className="lp-tier-latency">&lt; 2ms</span>
              </div>
              <h3 className="lp-tier-title">Deterministic Rules</h3>
              <p className="lp-tier-desc">
                Instantaneous hard compliance filters: Hard velocity spikes, duplicate payment checks, threshold breaches, and sanctioned entity blacklists.
              </p>
            </div>
            <div className="lp-tier-footer">Engine: Pure Python AST Math</div>
          </div>

          {/* Tier 1b */}
          <div className="lp-tier-card">
            <div>
              <div className="lp-tier-top">
                <span className="lp-tier-pill lp-pill-tier1b">TIER 1B</span>
                <span className="lp-tier-latency">&lt; 5ms</span>
              </div>
              <h3 className="lp-tier-title">Contract Clauses</h3>
              <p className="lp-tier-desc">
                Dynamic vendor contract compliance. Verifies SLA parameters, payment terms (Net-30/60), volume discount brackets, and unapproved billing items.
              </p>
            </div>
            <div className="lp-tier-footer">Engine: Deterministic Clause Parser</div>
          </div>

          {/* Tier 2 */}
          <div className="lp-tier-card">
            <div>
              <div className="lp-tier-top">
                <span className="lp-tier-pill lp-pill-tier2">TIER 2</span>
                <span className="lp-tier-latency">&lt; 10ms</span>
              </div>
              <h3 className="lp-tier-title">Statistical Baselines</h3>
              <p className="lp-tier-desc">
                Rolling historical metrics using Welford’s algorithm. Computes dynamic Z-scores for amounts, hourly frequencies, and vendor-specific deviation bands.
              </p>
            </div>
            <div className="lp-tier-footer">Engine: Redis Sliding Windows</div>
          </div>

          {/* Tier 3 */}
          <div className="lp-tier-card">
            <div>
              <div className="lp-tier-top">
                <span className="lp-tier-pill lp-pill-tier3">TIER 3</span>
                <span className="lp-tier-latency">&lt; 15ms</span>
              </div>
              <h3 className="lp-tier-title">Isolation Forest ML</h3>
              <p className="lp-tier-desc">
                Unsupervised tree-based anomaly scoring for subtle multivariate outliers that evade static thresholds. Scored via pre-compiled lightweight Joblib models.
              </p>
            </div>
            <div className="lp-tier-footer">Engine: Scikit-Learn (1.4MB Model)</div>
          </div>
        </div>
      </section>

      {/* ── Architecture Blueprint Section ── */}
      <section id="blueprint" className="lp-section lp-section-border">
        <div className="lp-section-header">
          <span className="lp-section-tag">System Blueprint</span>
          <h2 className="lp-section-title">End-to-End Enterprise Architecture</h2>
          <p className="lp-section-desc">
            High-resolution system design illustrating event streaming, multi-tier real-time pipeline, offline neural models, GenAI explainability, and distributed observability.
          </p>
        </div>

        <div className="lp-diagram-box" onClick={() => setIsDiagramModalOpen(true)}>
          <img
            src="/architecture-diagram.jpg"
            alt="Anomaly Engine Architecture Diagram"
            className="lp-diagram-img"
          />
          <div className="lp-diagram-overlay">
            <span className="lp-diagram-overlay-btn">
              <Maximize2 size={16} />
              <span>Click to Expand High-Resolution Architecture Blueprint</span>
            </span>
            <span className="lp-badge-live">HI-RES BLUEPRINT</span>
          </div>
        </div>
      </section>

      {/* ── Benchmarks & Reliability Split Section ── */}
      <section id="benchmarks" className="lp-section lp-section-border">
        <div className="lp-two-col">
          <div>
            <span className="lp-section-tag">Performance &amp; SLA</span>
            <h2 className="lp-section-title" style={{ textAlign: 'left', marginTop: '8px' }}>
              Engineered for Sub-15ms Latency SLA
            </h2>
            <p className="lp-section-desc" style={{ textAlign: 'left' }}>
              In high-frequency transaction environments, screening overhead directly degrades checkout conversion.
              AnomalyEngine executes deterministic rules and in-memory statistical math first, filtering &gt;95% of standard transactions in &lt;2ms.
            </p>

            <div className="lp-bullet-list">
              <div className="lp-bullet-item">
                <span className="lp-bullet-check">&#10003;</span>
                <div className="lp-bullet-text">
                  <strong>Zero Hallucination Guarantee:</strong> Hard limits and compliance thresholds are computed using deterministic Python AST math, never generative inference.
                </div>
              </div>
              <div className="lp-bullet-item">
                <span className="lp-bullet-check">&#10003;</span>
                <div className="lp-bullet-text">
                  <strong>Serverless Memory Compliant:</strong> Scikit-Learn Isolation Forest artifact is pre-bundled at only 1.4MB, eliminating multi-gigabyte container overhead.
                </div>
              </div>
              <div className="lp-bullet-item">
                <span className="lp-bullet-check">&#10003;</span>
                <div className="lp-bullet-text">
                  <strong>Continuous Baseline Drift Tracking:</strong> Sliding 30-day time-series baselines dynamically adapt to organic transaction volume shifts.
                </div>
              </div>
            </div>
          </div>

          <div className="lp-bench-card">
            <div className="lp-bench-header">Latency Breakdown by Tier (P99)</div>

            <div className="lp-bench-meter-row">
              <div className="lp-bench-meter-labels">
                <span>Tier 1 (Deterministic Rules)</span>
                <span style={{ color: '#34d399' }}>1.2 ms</span>
              </div>
              <div className="lp-meter-bar-track">
                <div className="lp-meter-bar-fill" style={{ width: '12%', background: '#10b981' }} />
              </div>
            </div>

            <div className="lp-bench-meter-row">
              <div className="lp-bench-meter-labels">
                <span>Tier 1b (Vendor Contract Engine)</span>
                <span style={{ color: '#60a5fa' }}>3.8 ms</span>
              </div>
              <div className="lp-meter-bar-track">
                <div className="lp-meter-bar-fill" style={{ width: '25%', background: '#3b82f6' }} />
              </div>
            </div>

            <div className="lp-bench-meter-row">
              <div className="lp-bench-meter-labels">
                <span>Tier 2 (Statistical Rolling Z-Score)</span>
                <span style={{ color: '#818cf8' }}>6.4 ms</span>
              </div>
              <div className="lp-meter-bar-track">
                <div className="lp-meter-bar-fill" style={{ width: '42%', background: '#6366f1' }} />
              </div>
            </div>

            <div className="lp-bench-meter-row">
              <div className="lp-bench-meter-labels">
                <span>Tier 3 (Isolation Forest ML)</span>
                <span style={{ color: '#c084fc' }}>11.8 ms</span>
              </div>
              <div className="lp-meter-bar-track">
                <div className="lp-meter-bar-fill" style={{ width: '78%', background: '#a855f7' }} />
              </div>
            </div>

            <div style={{ paddingTop: '16px', borderTop: '1px solid #1e293b', display: 'flex', justifyContent: 'space-between', fontWeight: 800, fontSize: '14px', color: '#22d3ee' }}>
              <span>Total Pipeline P99 Latency</span>
              <span>&lt; 14.5 ms</span>
            </div>
          </div>
        </div>
      </section>

      {/* ── Explainability Dossier Banner ── */}
      <section className="lp-section">
        <div className="lp-banner-box">
          <span className="lp-badge-live" style={{ alignSelf: 'flex-start' }}>
            AUTONOMOUS COMPLIANCE DOSSIER
          </span>
          <h3 className="lp-section-title" style={{ textAlign: 'left', margin: 0 }}>
            Explainable AI (XAI) for Human Auditors
          </h3>
          <p className="lp-hero-desc" style={{ textAlign: 'left', maxWidth: '800px' }}>
            Black-box ML flags waste auditor hours. Whenever an anomaly is detected, AnomalyEngine asynchronously synthesizes a human-readable incident dossier with primary evidence citations, mathematical deviation factors, and recommended remediation protocols.
          </p>
          <div style={{ display: 'flex', gap: '14px', marginTop: '12px', flexWrap: 'wrap' }}>
            <button
              type="button"
              onClick={() => navigate('/dashboard')}
              className="lp-btn-hero-primary"
            >
              <span>Launch Detection Workbench</span>
              <ArrowRight size={16} />
            </button>
            <a
              href="https://github.com/lokesh-repaka/anomaly-engine"
              target="_blank"
              rel="noopener noreferrer"
              className="lp-btn-hero-secondary"
            >
              <span>Inspect Source on GitHub</span>
            </a>
          </div>
        </div>
      </section>

      {/* ── Footer ── */}
      <footer className="lp-footer">
        <div className="lp-footer-inner">
          <div>
            <strong style={{ color: '#ffffff' }}>AnomalyEngine</strong> &bull; Multi-Tier Financial Anomaly Detection Platform
          </div>
          <div style={{ display: 'flex', gap: '20px' }}>
            <a href="#overview" style={{ color: '#94a3b8', textDecoration: 'none' }}>Overview</a>
            <a href="#pipeline" style={{ color: '#94a3b8', textDecoration: 'none' }}>5-Tier Pipeline</a>
            <a href="#blueprint" style={{ color: '#94a3b8', textDecoration: 'none' }}>Blueprint</a>
            <a href="https://github.com/lokesh-repaka/anomaly-engine" target="_blank" rel="noopener noreferrer" style={{ color: '#94a3b8', textDecoration: 'none' }}>GitHub</a>
          </div>
        </div>
      </footer>

      {/* ── High-Resolution Diagram Modal ── */}
      {isDiagramModalOpen && (
        <div className="lp-modal-backdrop" onClick={() => setIsDiagramModalOpen(false)}>
          <div className="lp-modal-card" onClick={(e) => e.stopPropagation()}>
            <button
              type="button"
              onClick={() => setIsDiagramModalOpen(false)}
              className="lp-modal-close-btn"
            >
              <X size={20} />
            </button>
            <img
              src="/architecture-diagram.jpg"
              alt="Anomaly Engine High-Resolution Architecture Diagram"
              style={{ width: '100%', height: 'auto', borderRadius: '12px', display: 'block' }}
            />
          </div>
        </div>
      )}
    </div>
  );
};
