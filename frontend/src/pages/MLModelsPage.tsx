import { useEffect, useState } from 'react';
import {
  RotateCcw,
  CheckCircle2,
  AlertCircle,
  Play,
  Layers,
  Sparkles,
  Shield,
  Activity,
  Cpu,
} from 'lucide-react';
import { PageShell } from '../components/layout/PageShell';
import { Card } from '../components/ui/Card';
import {
  mlApi,
  mlGbmApi,
  mlVaeApi,
  mlGraphApi,
  mlTcnApi,
  healthApi,
} from '../api/endpoints';
import { useToast } from '../context/ToastContext';
import { formatDate } from '../utils/formatters';
import type {
  FeedbackModelInfo,
  GBMModelInfo,
  VAEModelInfo,
  GraphModelInfo,
  TCNModelInfo,
  HealthResponse,
} from '../types';
import { GBMModelCard } from '../components/ml/GBMModelCard';
import { VAEModelCard } from '../components/ml/VAEModelCard';
import { GraphModelCard } from '../components/ml/GraphModelCard';
import { TCNModelCard } from '../components/ml/TCNModelCard';
import './MLModelsPage.css';

/* ── Actual feature names from the backend (FEATURE_NAMES in src/schemas/features.py) ── */
const REAL_FEATURES = [
  { name: 'account_avg_amount_30d', description: 'Average transaction amount over past 30 days' },
  { name: 'account_std_amount_30d', description: 'Standard deviation of amounts over past 30 days' },
  { name: 'account_txn_count_7d', description: 'Transaction count in past 7 days' },
  { name: 'account_txn_count_24h', description: 'Transaction count in past 24 hours' },
  { name: 'amount_to_avg_ratio', description: 'Ratio of current amount to 30-day average' },
  { name: 'time_since_last_txn_hours', description: 'Hours since previous transaction' },
  { name: 'is_new_vendor', description: 'Whether the vendor is new for this account' },
  { name: 'hour_of_day', description: 'Hour of day (0-23)' },
  { name: 'day_of_week', description: 'Day of week (0=Monday, 6=Sunday)' },
  { name: 'amount_log', description: 'Natural log of amount — ln(amount + 1)' },
];

export function MLModelsPage() {
  const { success, error: toastError } = useToast();

  const [feedbackModel, setFeedbackModel] = useState<FeedbackModelInfo | null>(null);
  const [gbmModel, setGbmModel] = useState<GBMModelInfo | null>(null);
  const [vaeModel, setVaeModel] = useState<VAEModelInfo | null>(null);
  const [graphModel, setGraphModel] = useState<GraphModelInfo | null>(null);
  const [tcnModel, setTcnModel] = useState<TCNModelInfo | null>(null);
  const [health, setHealth] = useState<HealthResponse | null>(null);

  const [loading, setLoading] = useState(true);
  const [training, setTraining] = useState(false);
  const [dryRun, setDryRun] = useState(false);

  const fetchData = async () => {
    setLoading(true);
    try {
      const [fRes, gbmRes, vaeRes, graphRes, tcnRes, healthRes] = await Promise.allSettled([
        mlApi.feedbackModelInfo(),
        mlGbmApi.status(),
        mlVaeApi.status(),
        mlGraphApi.status(),
        mlTcnApi.status(),
        healthApi.check(),
      ]);

      if (fRes.status === 'fulfilled') setFeedbackModel(fRes.value);
      if (gbmRes.status === 'fulfilled') setGbmModel(gbmRes.value);
      if (vaeRes.status === 'fulfilled') setVaeModel(vaeRes.value);
      if (graphRes.status === 'fulfilled') setGraphModel(graphRes.value);
      if (tcnRes.status === 'fulfilled') setTcnModel(tcnRes.value);
      if (healthRes.status === 'fulfilled') setHealth(healthRes.value);
    } catch {
      // Settled handling
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchData();
  }, []);

  const handleTrainFeedback = async () => {
    setTraining(true);
    try {
      await mlApi.trainFeedback(dryRun);
      success(
        dryRun ? 'Dry Run Complete' : 'Model Trained',
        dryRun
          ? 'Evaluation completed without updating the live model.'
          : 'Supervised model retrained with latest feedback data and loaded for inference.'
      );
      fetchData();
    } catch (err: unknown) {
      toastError('Training Failed', (err as Error).message || 'Could not train model.');
    } finally {
      setTraining(false);
    }
  };

  const isFeedbackTrained = feedbackModel?.is_trained ?? false;

  return (
    <PageShell
      title="ML Intelligence & Detection Tiers"
      subtitle="Autonomous multi-model machine learning architecture for enterprise fraud & anomaly defense"
    >
      <div style={{ display: 'flex', flexDirection: 'column', gap: '20px' }}>

        {/* ── Architecture Overview Flow ── */}
        <Card
          title="Multi-Tier Autonomous Defense Pipeline"
          subtitle="Real-time sub-millisecond evaluation sequence across deterministic, deep learning, and graph layers"
        >
          <div className="pipeline-flow">
            <div className="pipeline-step">
              <div className="pipeline-step-num">0</div>
              <div className="pipeline-step-title">Semantic AI Engine</div>
              <div className="pipeline-step-desc">
                Laya OSS / Jev evaluates intent, context, and semantic fraud.
              </div>
            </div>
            <div className="pipeline-step">
              <div className="pipeline-step-num">1-2</div>
              <div className="pipeline-step-title">Rules & Contracts</div>
              <div className="pipeline-step-desc">
                Thresholds, duplicate suppression, SLA contracts & Z-score statistics.
              </div>
            </div>
            <div className="pipeline-step">
              <div className="pipeline-step-num">3</div>
              <div className="pipeline-step-title">Isolation Forest</div>
              <div className="pipeline-step-desc">
                Unsupervised partitioning of 10-D transaction vectors.
              </div>
            </div>
            <div className="pipeline-step">
              <div className="pipeline-step-num">4</div>
              <div className="pipeline-step-title">Supervised Feedback</div>
              <div className="pipeline-step-desc">
                Continuous active learning retrained from human triage actions.
              </div>
            </div>
            <div className="pipeline-step">
              <div className="pipeline-step-num" style={{ background: 'rgba(16, 185, 129, 0.15)', color: '#10b981' }}>5</div>
              <div className="pipeline-step-title">Gradient Boosted Trees</div>
              <div className="pipeline-step-desc">
                XGBoost / LightGBM with calibrated probabilities and feature importances.
              </div>
            </div>
            <div className="pipeline-step">
              <div className="pipeline-step-num" style={{ background: 'rgba(139, 92, 246, 0.15)', color: '#8b5cf6' }}>6</div>
              <div className="pipeline-step-title">Deep VAE Autoencoder</div>
              <div className="pipeline-step-desc">
                Unsupervised latent space compression flagging high reconstruction errors.
              </div>
            </div>
            <div className="pipeline-step">
              <div className="pipeline-step-num" style={{ background: 'rgba(236, 72, 153, 0.15)', color: '#ec4899' }}>7</div>
              <div className="pipeline-step-title">GraphSAGE Network</div>
              <div className="pipeline-step-desc">
                Entity graph mapping money mule rings and circular payment cycles.
              </div>
            </div>
            <div className="pipeline-step">
              <div className="pipeline-step-num" style={{ background: 'rgba(6, 182, 212, 0.15)', color: '#06b6d4' }}>8</div>
              <div className="pipeline-step-title">Time-Series TCN</div>
              <div className="pipeline-step-desc">
                Causal dilated convolutions across transaction history windows.
              </div>
            </div>
          </div>
        </Card>

        {/* ── Tier 5: Gradient Boosted Trees (XGBoost / LightGBM) ── */}
        <GBMModelCard model={gbmModel} onRefresh={fetchData} />

        {/* ── Tier 6: Variational Autoencoder (PyTorch VAE) ── */}
        <VAEModelCard model={vaeModel} onRefresh={fetchData} />

        {/* ── Tier 7: Graph Neural Network (GraphSAGE) ── */}
        <GraphModelCard model={graphModel} onRefresh={fetchData} />

        {/* ── Tier 8: Time-Series TCN ── */}
        <TCNModelCard model={tcnModel} onRefresh={fetchData} />

        {/* ── Tier 4: Supervised Feedback Classifier ── */}
        <Card
          title={
            <div style={{ display: 'flex', alignItems: 'center', gap: '10px' }}>
              <span style={{ color: 'var(--text-primary)', fontWeight: 700 }}>Supervised Feedback Classifier</span>
              <span className="ml-tier-badge tier-supervised">Tier 4 · Active Learning</span>
            </div>
          }
          subtitle="Continuous supervised classifier retrained directly from human compliance officer decisions"
          actions={
            <div className="ml-action-toolbar">
              <div
                className="ml-toggle-wrapper"
                onClick={() => setDryRun(!dryRun)}
                title="Simulate training without persisting to production"
              >
                <div className={`ml-toggle-track ${dryRun ? 'checked' : ''}`}>
                  <div className="ml-toggle-thumb" />
                </div>
                <span style={{ fontSize: '11px', fontWeight: 500 }}>Dry Run</span>
              </div>

              <button
                className="ml-train-btn"
                style={{
                  background: 'linear-gradient(135deg, #6366f1 0%, #4f46e5 100%)',
                  boxShadow: '0 4px 14px rgba(99, 102, 241, 0.35)',
                }}
                onClick={handleTrainFeedback}
                disabled={training}
              >
                <Play size={14} className={training ? 'animate-spin' : ''} />
                {training ? 'Training...' : isFeedbackTrained ? 'Retrain Feedback Model' : 'Train Feedback Model'}
              </button>
            </div>
          }
        >
          <div>
            <div className="ml-meta-strip">
              <div className="ml-meta-cell">
                <span className="ml-meta-label">Operational Status</span>
                <span className="ml-meta-value">
                  {isFeedbackTrained ? (
                    <>
                      <span className="ml-beacon-dot active" />
                      <span style={{ color: '#818cf8' }}>Active & Trained (RandomForest / HistGBM)</span>
                    </>
                  ) : (
                    <>
                      <span className="ml-beacon-dot waiting" />
                      <span style={{ color: 'var(--text-muted)' }}>Awaiting Decisions (Review in Triage Queue)</span>
                    </>
                  )}
                </span>
              </div>

              <div className="ml-meta-cell">
                <span className="ml-meta-label">Model Version</span>
                <span className="ml-meta-value font-mono text-xs">
                  {feedbackModel?.model_version && feedbackModel.model_version !== 'none'
                    ? feedbackModel.model_version
                    : 'Not Generated'}
                </span>
              </div>

              <div className="ml-meta-cell">
                <span className="ml-meta-label">Training Decisions</span>
                <span className="ml-meta-value">
                  {feedbackModel?.samples_count ? (
                    <span>
                      <strong className="font-mono">{feedbackModel.samples_count}</strong> labels
                      <span style={{ color: '#ef4444', marginLeft: '6px', fontSize: '12px' }}>
                        ({feedbackModel.confirmed_count ?? 0} Confirmed)
                      </span>
                      <span style={{ color: '#10b981', marginLeft: '4px', fontSize: '12px' }}>
                        ({feedbackModel.dismissed_count ?? 0} Dismissed)
                      </span>
                    </span>
                  ) : (
                    <span style={{ color: 'var(--text-muted)' }}>0 Reviewed Records</span>
                  )}
                </span>
              </div>

              <div className="ml-meta-cell">
                <span className="ml-meta-label">Last Retrained</span>
                <span className="ml-meta-value text-xs">
                  {feedbackModel?.last_trained_at || feedbackModel?.trained_at
                    ? formatDate(feedbackModel.last_trained_at || feedbackModel.trained_at!)
                    : 'Never'}
                </span>
              </div>
            </div>

            {isFeedbackTrained && (() => {
              const metrics = feedbackModel?.metrics ?? feedbackModel?.evaluation_metrics ?? {};
              const accuracy = feedbackModel?.accuracy ?? metrics.accuracy;
              const precision = feedbackModel?.precision ?? metrics.precision;
              const recall = feedbackModel?.recall ?? metrics.recall;
              const f1 = feedbackModel?.f1 ?? metrics.f1;
              const rocAuc = feedbackModel?.roc_auc ?? metrics.roc_auc;

              if (accuracy == null && f1 == null && precision == null) return null;

              return (
                <div className="ml-metric-grid">
                  {accuracy != null && (
                    <div className="ml-metric-box accent-supervised">
                      <div className="ml-metric-title">Accuracy</div>
                      <div className="ml-metric-num">{(accuracy * 100).toFixed(1)}%</div>
                      <div className="ml-metric-sub">Human decision alignment</div>
                    </div>
                  )}
                  {precision != null && (
                    <div className="ml-metric-box accent-supervised">
                      <div className="ml-metric-title">Precision</div>
                      <div className="ml-metric-num">{(precision * 100).toFixed(1)}%</div>
                      <div className="ml-metric-sub">Escalation correctness</div>
                    </div>
                  )}
                  {recall != null && (
                    <div className="ml-metric-box accent-supervised">
                      <div className="ml-metric-title">Recall</div>
                      <div className="ml-metric-num">{(recall * 100).toFixed(1)}%</div>
                      <div className="ml-metric-sub">Confirmed anomaly coverage</div>
                    </div>
                  )}
                  {f1 != null && (
                    <div className="ml-metric-box accent-supervised">
                      <div className="ml-metric-title">F1 Score</div>
                      <div className="ml-metric-num">{(f1 * 100).toFixed(1)}%</div>
                      <div className="ml-metric-sub">Harmonic mean balance</div>
                    </div>
                  )}
                </div>
              );
            })()}
          </div>
        </Card>

        {/* ── Tier 3: Isolation Forest (Unsupervised) ── */}
        <Card
          title={
            <div style={{ display: 'flex', alignItems: 'center', gap: '10px' }}>
              <span style={{ color: 'var(--text-primary)', fontWeight: 700 }}>Isolation Forest</span>
              <span className="ml-tier-badge" style={{ background: 'rgba(59, 130, 246, 0.12)', color: '#60a5fa', border: '1px solid rgba(59, 130, 246, 0.25)' }}>
                Tier 3 · Unsupervised
              </span>
            </div>
          }
          subtitle="Multi-dimensional space partitioning isolating unusual transaction feature signatures"
        >
          <div className="ml-meta-strip">
            <div className="ml-meta-cell">
              <span className="ml-meta-label">Algorithm</span>
              <span className="ml-meta-value font-mono text-xs">sklearn.ensemble.IsolationForest</span>
            </div>
            <div className="ml-meta-cell">
              <span className="ml-meta-label">Feature Dimensions</span>
              <span className="ml-meta-value font-mono">10 Tabular Signals</span>
            </div>
            <div className="ml-meta-cell">
              <span className="ml-meta-label">Execution Mode</span>
              <span className="ml-meta-value">
                <span className="ml-beacon-dot active" />
                <span style={{ color: '#60a5fa' }}>Synchronous Inline Scoring (&lt; 1ms)</span>
              </span>
            </div>
            <div className="ml-meta-cell">
              <span className="ml-meta-label">Severity Cutoffs</span>
              <span className="ml-meta-value font-mono text-xs" style={{ color: 'var(--text-secondary)' }}>
                ≤ -0.20 (Crit) | ≤ -0.10 (High)
              </span>
            </div>
          </div>
        </Card>

        {/* ── Feature Vector Reference ── */}
        <Card
          title="10-Dimensional Tabular Feature Vector"
          subtitle="Real-time features dynamically extracted from transactions and 30-day historical ledgers"
        >
          <div className="recent-table-wrapper">
            <table className="recent-table">
              <thead>
                <tr>
                  <th>#</th>
                  <th>Feature Name</th>
                  <th>Description</th>
                </tr>
              </thead>
              <tbody>
                {REAL_FEATURES.map((f, idx) => (
                  <tr key={f.name}>
                    <td className="font-mono text-muted">{idx + 1}</td>
                    <td className="font-mono text-sm font-semibold">{f.name}</td>
                    <td className="text-secondary text-sm">{f.description}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>

      </div>
    </PageShell>
  );
}
