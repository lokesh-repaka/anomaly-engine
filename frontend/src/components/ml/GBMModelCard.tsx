import React, { useState } from 'react';
import {
  Play,
  BarChart3,
  ChevronDown,
  ChevronUp,
  Cpu,
  ShieldCheck,
  Zap,
} from 'lucide-react';
import { Card } from '../ui/Card';
import { Button } from '../ui/Button';
import { mlGbmApi } from '../../api/endpoints';
import { useToast } from '../../context/ToastContext';
import { formatDate } from '../../utils/formatters';
import type { GBMModelInfo, GBMFeatureImportanceItem } from '../../types';

interface GBMModelCardProps {
  model: GBMModelInfo | null;
  onRefresh: () => void;
}

export const GBMModelCard: React.FC<GBMModelCardProps> = ({ model, onRefresh }) => {
  const { success, error: toastError } = useToast();
  const [modelType, setModelType] = useState<'auto' | 'xgboost' | 'lightgbm' | 'hist_gradient_boosting'>('auto');
  const [dryRun, setDryRun] = useState(false);
  const [training, setTraining] = useState(false);
  const [importances, setImportances] = useState<GBMFeatureImportanceItem[]>([]);
  const [showingImportances, setShowingImportances] = useState(false);
  const [loadingImportances, setLoadingImportances] = useState(false);

  const isTrained = model?.is_trained ?? false;

  const handleTrain = async () => {
    setTraining(true);
    try {
      await mlGbmApi.train(modelType, dryRun);
      success(
        dryRun ? 'Dry Run Completed' : 'GBM Model Trained',
        dryRun
          ? 'Validation finished without saving to disk.'
          : 'Gradient Boosted Trees retrained and active for real-time inference.'
      );
      onRefresh();
    } catch (err: unknown) {
      toastError('Training Failed', (err as Error).message || 'Failed to train GBM model.');
    } finally {
      setTraining(false);
    }
  };

  const loadFeatureImportances = async () => {
    if (showingImportances) {
      setShowingImportances(false);
      return;
    }
    setLoadingImportances(true);
    try {
      const items = await mlGbmApi.featureImportances();
      setImportances(items);
      setShowingImportances(true);
    } catch {
      toastError('Error', 'Could not load feature importances.');
    } finally {
      setLoadingImportances(false);
    }
  };

  return (
    <Card
      title={
        <div style={{ display: 'flex', alignItems: 'center', gap: '10px' }}>
          <span style={{ color: 'var(--text-primary)', fontWeight: 700 }}>Gradient Boosted Trees</span>
          <span className="ml-tier-badge tier-gbm">Tier 5 · Supervised</span>
        </div>
      }
      subtitle="Gold-standard tabular classifier with native XGBoost & LightGBM"
      actions={
        <div className="ml-action-toolbar">
          {/* Engine Selector */}
          <select
            className="ml-select"
            value={modelType}
            onChange={(e) => setModelType(e.target.value as any)}
            title="Choose gradient boosting framework"
          >
            <option value="auto">⚡ Auto-Detect</option>
            <option value="xgboost">🚀 XGBoost 3.4</option>
            <option value="lightgbm">🍃 LightGBM 4.7</option>
            <option value="hist_gradient_boosting">📦 HistGBM (Sklearn)</option>
          </select>

          {/* Styled Toggle Pill for Dry Run */}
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

          {/* Upgraded Train Button */}
          <button
            className="ml-train-btn btn-gbm"
            onClick={handleTrain}
            disabled={training}
          >
            <Play size={14} className={training ? 'animate-spin' : ''} />
            {training ? 'Training...' : 'Train GBM Model'}
          </button>
        </div>
      }
    >
      <div>
        {/* Model Metadata Strip */}
        <div className="ml-meta-strip">
          <div className="ml-meta-cell">
            <span className="ml-meta-label">Operational Status</span>
            <span className="ml-meta-value">
              {isTrained ? (
                <>
                  <span className="ml-beacon-dot active" />
                  <span style={{ color: '#34d399' }}>Active & Trained ({model?.model_type || 'GBM'})</span>
                </>
              ) : (
                <>
                  <span className="ml-beacon-dot waiting" />
                  <span style={{ color: 'var(--text-muted)' }}>Awaiting Training (Needs 4+ Decisions)</span>
                </>
              )}
            </span>
          </div>

          <div className="ml-meta-cell">
            <span className="ml-meta-label">Artifact Version</span>
            <span className="ml-meta-value font-mono text-xs">
              {model?.model_version !== 'none' ? model?.model_version : 'Not Generated'}
            </span>
          </div>

          <div className="ml-meta-cell">
            <span className="ml-meta-label">Triage Dataset</span>
            <span className="ml-meta-value">
              {model?.samples_count ? (
                <span>
                  <strong className="font-mono">{model.samples_count}</strong> decisions
                  <span style={{ color: '#ef4444', marginLeft: '6px', fontSize: '12px' }}>
                    ({model.confirmed_count ?? 0} Confirmed)
                  </span>
                  <span style={{ color: '#10b981', marginLeft: '4px', fontSize: '12px' }}>
                    ({model.dismissed_count ?? 0} Dismissed)
                  </span>
                </span>
              ) : (
                <span style={{ color: 'var(--text-muted)' }}>0 Feedback Records</span>
              )}
            </span>
          </div>

          <div className="ml-meta-cell">
            <span className="ml-meta-label">Last Retrained</span>
            <span className="ml-meta-value text-xs">
              {model?.last_trained_at ? formatDate(model.last_trained_at) : 'Never'}
            </span>
          </div>
        </div>

        {/* KPI Metric Quadrants */}
        {isTrained && model?.metrics && (
          <div className="ml-metric-grid">
            <div className="ml-metric-box accent-gbm">
              <div className="ml-metric-title">Accuracy</div>
              <div className="ml-metric-num">{((model.metrics.accuracy ?? 0) * 100).toFixed(1)}%</div>
              <div className="ml-metric-sub">Overall decision match rate</div>
            </div>

            <div className="ml-metric-box accent-gbm">
              <div className="ml-metric-title">Precision</div>
              <div className="ml-metric-num">{((model.metrics.precision ?? 0) * 100).toFixed(1)}%</div>
              <div className="ml-metric-sub">Confirmed anomaly fidelity</div>
            </div>

            <div className="ml-metric-box accent-gbm">
              <div className="ml-metric-title">Recall</div>
              <div className="ml-metric-num">{((model.metrics.recall ?? 0) * 100).toFixed(1)}%</div>
              <div className="ml-metric-sub">Fraud signal coverage</div>
            </div>

            <div className="ml-metric-box accent-gbm">
              <div className="ml-metric-title">ROC-AUC</div>
              <div className="ml-metric-num">{(model.metrics.roc_auc ?? 1.0).toFixed(3)}</div>
              <div className="ml-metric-sub">Class separation score</div>
            </div>
          </div>
        )}

        {/* Cross-Validation Highlight Strip */}
        {isTrained && model?.cv_metrics && Object.keys(model.cv_metrics).length > 0 && (
          <div className="ml-cv-strip">
            <div style={{ display: 'flex', alignItems: 'center', gap: '8px', color: '#818cf8' }}>
              <ShieldCheck size={16} />
              <span style={{ fontWeight: 600 }}>Stratified 5-Fold Cross Validation:</span>
            </div>
            <div style={{ display: 'flex', gap: '16px', fontFamily: 'monospace', fontSize: '12px' }}>
              <span>
                Mean Acc: <strong style={{ color: '#f8fafc' }}>{((model.cv_metrics.cv_mean_accuracy ?? 0) * 100).toFixed(1)}%</strong>
              </span>
              <span>
                Mean F1: <strong style={{ color: '#f8fafc' }}>{(model.cv_metrics.cv_mean_f1 ?? 0).toFixed(3)}</strong>
              </span>
              <span>
                ROC-AUC: <strong style={{ color: '#f8fafc' }}>{(model.cv_metrics.cv_mean_roc_auc ?? 1.0).toFixed(3)}</strong>
              </span>
            </div>
          </div>
        )}

        {/* Feature Importances Drawer */}
        {isTrained && (
          <div style={{ marginTop: '14px' }}>
            <Button
              variant="secondary"
              size="sm"
              onClick={loadFeatureImportances}
              disabled={loadingImportances}
              style={{
                display: 'inline-flex',
                alignItems: 'center',
                gap: '6px',
                borderRadius: '7px',
              }}
            >
              <BarChart3 size={14} />
              {showingImportances ? 'Hide Feature Importance Breakdown' : 'Inspect Feature Importance Breakdown'}
              {showingImportances ? <ChevronUp size={14} /> : <ChevronDown size={14} />}
            </Button>

            {showingImportances && importances.length > 0 && (
              <div style={{ marginTop: '12px' }} className="feature-bars">
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '6px' }}>
                  <span style={{ fontSize: '12px', fontWeight: 600, color: 'var(--text-secondary)' }}>
                    Top Influential Feature Signals in Anomaly Classification:
                  </span>
                  <span style={{ fontSize: '11px', color: 'var(--text-muted)' }}>
                    Normalized Importance (Sum = 100%)
                  </span>
                </div>
                {importances.slice(0, 8).map((item) => (
                  <div key={item.feature} className="feature-bar-row">
                    <span className="feature-bar-name">#{item.rank} {item.feature}</span>
                    <div className="feature-bar-track">
                      <div
                        className="feature-bar-fill"
                        style={{ width: `${Math.min(100, Math.max(4, item.importance * 300))}%` }}
                      />
                    </div>
                    <span className="feature-bar-val">{(item.importance * 100).toFixed(1)}%</span>
                  </div>
                ))}
              </div>
            )}
          </div>
        )}
      </div>
    </Card>
  );
};
