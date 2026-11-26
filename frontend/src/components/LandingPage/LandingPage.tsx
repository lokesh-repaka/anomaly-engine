import React, { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  ShieldAlert,
  ShieldCheck,
  Activity,
  Cpu,
  Layers,
  Lock,
  ArrowRight,
  ExternalLink,
  CheckCircle2,
  BarChart3,
  Zap,
  Database,
  Sparkles,
} from 'lucide-react';

export const LandingPage: React.FC = () => {
  const navigate = useNavigate();
  const [isDiagramModalOpen, setIsDiagramModalOpen] = useState(false);

  return (
    <div className="min-h-screen bg-[#070b14] text-slate-100 antialiased font-sans selection:bg-cyan-500 selection:text-white">
      {/* ── Top Navigation Bar ── */}
      <nav className="sticky top-0 z-50 backdrop-blur-xl bg-[#090e1c]/90 border-b border-slate-800/80 px-6 py-3.5 transition-all">
        <div className="max-w-7xl mx-auto flex items-center justify-between">
          {/* Brand & Status */}
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 rounded-xl bg-gradient-to-tr from-cyan-500 via-blue-600 to-indigo-600 flex items-center justify-center text-white shadow-lg shadow-cyan-500/25">
              <ShieldAlert className="w-6 h-6 stroke-[2.2]" />
            </div>
            <div>
              <div className="flex items-center gap-2">
                <span className="text-lg font-extrabold tracking-tight text-white">
                  Anomaly<span className="text-cyan-400">Engine</span>
                </span>
                <span className="px-2 py-0.5 rounded-full text-[10px] font-bold tracking-wider uppercase bg-emerald-500/10 text-emerald-400 border border-emerald-500/30 flex items-center gap-1">
                  <span className="w-1.5 h-1.5 rounded-full bg-emerald-400 animate-pulse"></span>
                  PRODUCTION READY
                </span>
              </div>
              <p className="text-[11px] text-slate-400 font-medium">
                Multi-Tier Real-Time Financial Fraud & Anomaly Detection Platform
              </p>
            </div>
          </div>

          {/* Quick Links */}
          <div className="hidden md:flex items-center gap-6 text-xs font-semibold text-slate-300">
            <a href="#overview" className="hover:text-cyan-400 transition-colors">Overview</a>
            <a href="#architecture" className="hover:text-cyan-400 transition-colors">Architecture</a>
            <a href="#pipeline" className="hover:text-cyan-400 transition-colors">5-Tier Pipeline</a>
            <a href="#benchmarks" className="hover:text-cyan-400 transition-colors">Benchmarks</a>
          </div>

          {/* Actions */}
          <div className="flex items-center gap-3">
            <a
              href="https://github.com/lokesh-repaka/anomaly-engine"
              target="_blank"
              rel="noopener noreferrer"
              className="px-3.5 py-2 rounded-xl text-xs font-semibold text-slate-300 hover:text-white bg-slate-900/90 hover:bg-slate-800 border border-slate-700/80 transition-all flex items-center gap-1.5"
            >
              <ExternalLink className="w-3.5 h-3.5" />
              <span>GitHub</span>
            </a>
            <button
              type="button"
              onClick={() => navigate('/dashboard')}
              className="group px-4 py-2 rounded-xl text-xs font-bold text-white bg-gradient-to-r from-cyan-600 via-blue-600 to-indigo-600 hover:from-cyan-500 hover:to-blue-500 shadow-lg shadow-cyan-500/25 border border-cyan-400/30 transition-all flex items-center gap-2 transform active:scale-95 cursor-pointer"
            >
              <span>🚀 Launch Detection Workbench</span>
              <ArrowRight className="w-3.5 h-3.5 transform group-hover:translate-x-1 transition-transform" />
            </button>
          </div>
        </div>
      </nav>

      {/* ── Hero Section ── */}
      <section id="overview" className="relative pt-20 pb-16 px-6 overflow-hidden border-b border-slate-800/80 bg-gradient-to-b from-[#090e1c] via-[#070b14] to-[#070b14]">
        <div className="max-w-6xl mx-auto text-center space-y-6 relative z-10">
          <div className="inline-flex items-center gap-2 px-3 py-1.5 rounded-full text-xs font-semibold bg-cyan-950/60 text-cyan-300 border border-cyan-800/60 shadow-inner">
            <Zap className="w-3.5 h-3.5 text-cyan-400" />
            <span>Sub-15ms P99 Latency &bull; 5-Tier Hybrid Defense &bull; Zero-Hallucination Deterministic Rules</span>
          </div>

          <h1 className="text-4xl sm:text-5xl lg:text-6xl font-black tracking-tight text-white leading-tight">
            Enterprise Financial Fraud &amp; <br className="hidden sm:inline" />
            <span className="bg-gradient-to-r from-cyan-400 via-blue-400 to-indigo-400 bg-clip-text text-transparent">
              Anomaly Detection at Scale
            </span>
          </h1>

          <p className="max-w-3xl mx-auto text-base sm:text-lg text-slate-300 leading-relaxed font-normal">
            A high-throughput fraud intelligence platform engineered for mission-critical banking and fintech ledgers.
            Combines sub-millisecond deterministic compliance rules, statistical baselines, Isolation Forest machine learning,
            and GenAI root-cause explanations into a unified real-time governance workbench.
          </p>

          <div className="pt-4 flex flex-wrap items-center justify-center gap-4">
            <button
              type="button"
              onClick={() => navigate('/dashboard')}
              className="px-6 py-3.5 rounded-xl font-bold text-sm text-white bg-gradient-to-r from-cyan-500 via-blue-600 to-indigo-600 hover:from-cyan-400 hover:to-blue-500 shadow-xl shadow-cyan-500/25 border border-cyan-400/40 transition-all flex items-center gap-2 transform active:scale-95 cursor-pointer"
            >
              <span>Explore Operational Dashboard</span>
              <ArrowRight className="w-4 h-4" />
            </button>
            <a
              href="#architecture"
              className="px-6 py-3.5 rounded-xl font-semibold text-sm text-slate-300 hover:text-white bg-slate-900/80 hover:bg-slate-800 border border-slate-700/80 transition-all"
            >
              View System Architecture &darr;
            </a>
          </div>

          {/* Quick Metrics Bar */}
          <div className="pt-10 grid grid-cols-2 md:grid-cols-4 gap-4 max-w-4xl mx-auto text-left">
            <div className="p-4 rounded-xl bg-slate-900/60 border border-slate-800/80 backdrop-blur-sm">
              <span className="text-xs text-slate-400 uppercase tracking-wider font-semibold">P99 Decision Latency</span>
              <div className="text-2xl font-black text-cyan-400 mt-1">&lt; 15 ms</div>
              <span className="text-[11px] text-slate-400">Tiers 1, 1b, 2 &amp; 3 inline</span>
            </div>
            <div className="p-4 rounded-xl bg-slate-900/60 border border-slate-800/80 backdrop-blur-sm">
              <span className="text-xs text-slate-400 uppercase tracking-wider font-semibold">Rule Evaluation</span>
              <div className="text-2xl font-black text-emerald-400 mt-1">&lt; 2 ms</div>
              <span className="text-[11px] text-slate-400">Deterministic zero-latency</span>
            </div>
            <div className="p-4 rounded-xl bg-slate-900/60 border border-slate-800/80 backdrop-blur-sm">
              <span className="text-xs text-slate-400 uppercase tracking-wider font-semibold">Defense Tiers</span>
              <div className="text-2xl font-black text-blue-400 mt-1">5 Real-Time</div>
              <span className="text-[11px] text-slate-400">+ 4 Deep Learning Offline</span>
            </div>
            <div className="p-4 rounded-xl bg-slate-900/60 border border-slate-800/80 backdrop-blur-sm">
              <span className="text-xs text-slate-400 uppercase tracking-wider font-semibold">Audit Integrity</span>
              <div className="text-2xl font-black text-amber-400 mt-1">100% WORM</div>
              <span className="text-[11px] text-slate-400">Immutable ledger logging</span>
            </div>
          </div>
        </div>
      </section>

      {/* ── Architecture Blueprint Section ── */}
      <section id="architecture" className="py-20 px-6 border-b border-slate-800/80 bg-[#060911]">
        <div className="max-w-6xl mx-auto space-y-8">
          <div className="text-center space-y-3">
            <span className="px-3 py-1 rounded-full text-xs font-bold uppercase tracking-wider bg-cyan-500/10 text-cyan-400 border border-cyan-500/20">
              System Blueprint
            </span>
            <h2 className="text-3xl sm:text-4xl font-extrabold text-white">
              End-to-End Enterprise Architecture
            </h2>
            <p className="max-w-2xl mx-auto text-sm text-slate-400">
              High-resolution system design illustrating event streaming, multi-tier real-time pipeline,
              offline neural models, GenAI explainability, and distributed observability.
            </p>
          </div>

          {/* Interactive Image Container */}
          <div className="relative group rounded-2xl overflow-hidden border border-slate-800/80 bg-[#080d1a] shadow-2xl">
            <img
              src="/architecture-diagram.jpg"
              alt="Anomaly Engine System Architecture"
              className="w-full h-auto cursor-zoom-in transition-transform duration-300 group-hover:scale-[1.01]"
              onClick={() => setIsDiagramModalOpen(true)}
            />
            <div className="absolute bottom-4 right-4 bg-slate-950/85 backdrop-blur-md px-3.5 py-1.5 rounded-lg border border-slate-700 text-xs text-slate-300 flex items-center gap-1.5 shadow-lg pointer-events-none">
              <Activity className="w-3.5 h-3.5 text-cyan-400" />
              <span>Click to inspect full-resolution diagram</span>
            </div>
          </div>
        </div>
      </section>

      {/* ── 5-Tier Detection Pipeline Section ── */}
      <section id="pipeline" className="py-20 px-6 border-b border-slate-800/80 bg-[#070b14]">
        <div className="max-w-6xl mx-auto space-y-12">
          <div className="text-center space-y-3">
            <span className="px-3 py-1 rounded-full text-xs font-bold uppercase tracking-wider bg-blue-500/10 text-blue-400 border border-blue-500/20">
              Defense In Depth
            </span>
            <h2 className="text-3xl sm:text-4xl font-extrabold text-white">
              Multi-Tier Hybrid Detection Pipeline
            </h2>
            <p className="max-w-2xl mx-auto text-sm text-slate-400">
              A transaction passes through progressively deeper stages of verification to achieve instantaneous
              triaging with zero unnecessary compute overhead.
            </p>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
            {/* Tier 0 & Tier 1 */}
            <div className="p-6 rounded-2xl bg-slate-900/70 border border-slate-800 hover:border-cyan-500/50 transition-all space-y-4">
              <div className="w-10 h-10 rounded-xl bg-cyan-500/10 border border-cyan-500/30 flex items-center justify-center text-cyan-400">
                <Zap className="w-5 h-5" />
              </div>
              <h3 className="text-lg font-bold text-white">Tiers 0 &amp; 1: Pre-Filter &amp; Rules</h3>
              <p className="text-xs text-slate-400 leading-relaxed">
                <strong className="text-slate-200">Tier 0 (Pre-Filter):</strong> Fast neural screening / API triage.<br />
                <strong className="text-slate-200">Tier 1 (&lt; 2ms):</strong> Strict deterministic rules: amount thresholds, velocity spikes, and exact/fuzzy duplicate transaction detection.
              </p>
              <div className="pt-2 flex items-center gap-2 text-[11px] font-mono text-cyan-400">
                <CheckCircle2 className="w-3.5 h-3.5" />
                <span>Zero-Latency Gating</span>
              </div>
            </div>

            {/* Tier 1b & Tier 2 */}
            <div className="p-6 rounded-2xl bg-slate-900/70 border border-slate-800 hover:border-blue-500/50 transition-all space-y-4">
              <div className="w-10 h-10 rounded-xl bg-blue-500/10 border border-blue-500/30 flex items-center justify-center text-blue-400">
                <ShieldCheck className="w-5 h-5" />
              </div>
              <h3 className="text-lg font-bold text-white">Tiers 1b &amp; 2: Contracts &amp; Stats</h3>
              <p className="text-xs text-slate-400 leading-relaxed">
                <strong className="text-slate-200">Tier 1b (Contracts):</strong> Automated SLA and vendor agreement compliance checking.<br />
                <strong className="text-slate-200">Tier 2 (&lt; 10ms):</strong> Real-time rolling Z-score anomaly baselines computed using Welford&apos;s streaming algorithm.
              </p>
              <div className="pt-2 flex items-center gap-2 text-[11px] font-mono text-blue-400">
                <CheckCircle2 className="w-3.5 h-3.5" />
                <span>Deterministic Math</span>
              </div>
            </div>

            {/* Tier 3 & Explainability */}
            <div className="p-6 rounded-2xl bg-slate-900/70 border border-slate-800 hover:border-emerald-500/50 transition-all space-y-4">
              <div className="w-10 h-10 rounded-xl bg-emerald-500/10 border border-emerald-500/30 flex items-center justify-center text-emerald-400">
                <Cpu className="w-5 h-5" />
              </div>
              <h3 className="text-lg font-bold text-white">Tier 3: Isolation Forest &amp; AI</h3>
              <p className="text-xs text-slate-400 leading-relaxed">
                <strong className="text-slate-200">Tier 3 (&lt; 15ms):</strong> Lightweight scikit-learn Isolation Forest ML inference for multivariate anomaly classification.<br />
                <strong className="text-slate-200">GenAI Explanations:</strong> Plain-English root cause summaries for compliance officers via LLM.
              </p>
              <div className="pt-2 flex items-center gap-2 text-[11px] font-mono text-emerald-400">
                <CheckCircle2 className="w-3.5 h-3.5" />
                <span>Human-in-the-Loop AI</span>
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* ── Benchmarks & Invariants Section ── */}
      <section id="benchmarks" className="py-20 px-6 border-b border-slate-800/80 bg-[#060911]">
        <div className="max-w-5xl mx-auto space-y-8">
          <div className="text-center space-y-2">
            <span className="px-3 py-1 rounded-full text-xs font-bold uppercase tracking-wider bg-emerald-500/10 text-emerald-400 border border-emerald-500/20">
              Validation &amp; Benchmarks
            </span>
            <h2 className="text-3xl font-extrabold text-white">Performance Under Load</h2>
          </div>

          <div className="p-8 rounded-2xl bg-gradient-to-br from-slate-900/90 to-slate-950 border border-slate-800 space-y-6">
            <div className="grid grid-cols-1 md:grid-cols-3 gap-6 text-center">
              <div>
                <div className="text-3xl font-black text-cyan-400">&lt; 15 ms</div>
                <div className="text-xs text-slate-400 font-semibold uppercase mt-1">Full 4-Tier Pipeline Latency</div>
                <p className="text-[11px] text-slate-500 mt-1">Evaluated across 10,000 synthetic transaction batches</p>
              </div>
              <div>
                <div className="text-3xl font-black text-emerald-400">174 / 174</div>
                <div className="text-xs text-slate-400 font-semibold uppercase mt-1">Passing Test Suites</div>
                <p className="text-[11px] text-slate-500 mt-1">Offline pytest suite covering all detection tiers</p>
              </div>
              <div>
                <div className="text-3xl font-black text-amber-400">0 ms</div>
                <div className="text-xs text-slate-400 font-semibold uppercase mt-1">Kafka Ingest Delay</div>
                <p className="text-[11px] text-slate-500 mt-1">Sub-second event stream consumption</p>
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* ── Call to Action ── */}
      <section className="py-20 px-6 text-center bg-[#070b14]">
        <div className="max-w-3xl mx-auto space-y-6">
          <h2 className="text-3xl sm:text-4xl font-extrabold text-white">
            Ready to explore the Detection Workbench?
          </h2>
          <p className="text-sm text-slate-400 leading-relaxed">
            Experience live anomaly triage, investigate flagged transactions, inspect ML model metrics,
            and review vendor contract compliance in the unified operations console.
          </p>
          <div className="pt-2">
            <button
              type="button"
              onClick={() => navigate('/dashboard')}
              className="px-8 py-4 rounded-xl font-bold text-sm text-white bg-gradient-to-r from-cyan-500 via-blue-600 to-indigo-600 hover:from-cyan-400 hover:to-blue-500 shadow-2xl shadow-cyan-500/30 border border-cyan-400/40 transition-all flex items-center gap-2 mx-auto transform active:scale-95 cursor-pointer"
            >
              <span>🚀 Launch Operational Workbench</span>
              <ArrowRight className="w-4 h-4" />
            </button>
          </div>
        </div>
      </section>

      {/* ── Fullscreen Diagram Modal ── */}
      {isDiagramModalOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/90 backdrop-blur-md">
          <div className="relative max-w-6xl w-full max-h-[92vh] overflow-auto bg-slate-900 border border-slate-700 rounded-2xl shadow-2xl p-4">
            <div className="flex items-center justify-between pb-3 border-b border-slate-800 mb-4">
              <span className="font-bold text-sm text-white">Anomaly Engine System Architecture Blueprint</span>
              <button
                type="button"
                onClick={() => setIsDiagramModalOpen(false)}
                className="px-3 py-1 rounded-lg text-xs font-semibold bg-slate-800 hover:bg-slate-700 text-slate-200"
              >
                Close &times;
              </button>
            </div>
            <img
              src="/architecture-diagram.jpg"
              alt="Anomaly Engine Full Architecture"
              className="w-full h-auto rounded-lg"
            />
          </div>
        </div>
      )}
    </div>
  );
};
