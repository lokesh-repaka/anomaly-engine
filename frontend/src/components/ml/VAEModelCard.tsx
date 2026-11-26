import React, { useState } from 'react';
import {
  Play,
  Eye,
  ChevronDown,
  ChevronUp,
  Sparkles,
  Layers,
} from 'lucide-react';
import { Card } from '../ui/Card';
import { Button } from '../ui/Button';
import { mlVaeApi } from '../../api/endpoints';
import { useToast } from '../../context/ToastContext';
import { formatDate } from '../../utils/formatters';
import type { VAEModelInfo, VAELatentSpaceResponse } from '../../types';

interface VAEModelCardProps {
  model: VAEModelInfo | null;
  onRefresh: () => void;
}

export const VAEModelCard: React.FC<VAEModelCardProps> = ({ model, onRefresh }) => {
  const { success, error: toastError } = useToast();
  const [epochs, setEpochs] = useState<number>(30);
  const [latentDim, setLatentDim] = useState<number>(8);
  const [dryRun, setDryRun] = useState(false);
  const [training, setTraining] = useState(false);
  const [latentData, setLatentData] = useState<VAELatentSpaceResponse | null>(null);
  const [showingLatent, setShowingLatent] = useState(false);
  const [loadingLatent, setLoadingLatent] = useState(false);

  const isTrained = model?.is_trained ?? false;

  const handleTrain = async () => {
    setTraining(true);
    try {
      await mlVaeApi.train(epochs, latentDim, dryRun);
      success(
        dryRun ? 'Dry Run Completed' : 'VAE Model Trained',
        dryRun
          ? 'Validation finished without writing checkpoint.'
          : 'PyTorch VAE trained unsupervised and active for zero-day anomaly scoring.'
      );
      onRefresh();
    } catch (err: unknown) {
      toastError('Training Failed', (err as Error).message || 'Failed to train VAE model.');
    } finally {
      setTraining(false);
    }
  };

  const handleToggleLatent = async () => {
    if (showingLatent) {
      setShowingLatent(false);
      return;
    }
    setLoadingLatent(true);
    try {
      const data = await mlVaeApi.latentSpace();
      setLatentData(data);
      setShowingLatent(true);
    } catch {
      toastError('Error', 'Could not load latent space projection.');
    } finally {
      setLoadingLatent(false);
    }
  };

  return (
    <Card
      title={
        <div style={{ display: 'flex', alignItems: 'center', gap: '10px' }}>
          <span style={{ color: 'var(--text-primary)', fontWeight: 700 }}>Variational Autoencoder</span>
          <span className="ml-tier-badge tier-vae">Tier 6 · Unsupervised</span>
        </div>
      }
      subtitle="Deep neural compression detecting zero-day anomalies via latent reconstruction loss"
      actions={
        <div className="ml-action-toolbar">
          {/* Epochs Input */}
          <div style={{ display: 'flex', alignItems: 'center', gap: '5px', fontSize: '12px', color: 'var(--text-secondary)' }}>
            <span>Epochs:</span>
            <input
              type="number"
              min={10}
              max={200}
              className="ml-num-input"
              value={epochs}
              onChange={(e) => setEpochs(Number(e.target.value))}
              title="Number of training passes"
            />
          </div>

          {/* Latent Dim Select */}
          <select
            className="ml-select"
            value={latentDim}
            onChange={(e) => setLatentDim(Number(e.target.value))}
            title="Dimension of bottleneck latent space"
          >
            <option value={4}>Bottleneck: 4D</option>
            <option value={8}>Bottleneck: 8D</option>
            <option value={16}>Bottleneck: 16D</option>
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
            className="ml-train-btn btn-vae"
            onClick={handleTrain}
            disabled={training}
          >
            <Play size={14} className={training ? 'animate-spin' : ''} />
            {training ? 'Training...' : 'Train VAE Model'}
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
                  <span style={{ color: '#a78bfa' }}>Active & Trained (PyTorch VAE)</span>
                </>
              ) : (
                <>
                  <span className="ml-beacon-dot waiting" />
                  <span style={{ color: 'var(--text-muted)' }}>Ready to Train (Unsupervised)</span>
                </>
              )}
            </span>
          </div>

          <div className="ml-meta-cell">
            <span className="ml-meta-label">Bottleneck Topology</span>
            <span className="ml-meta-value">
              10D <span style={{ color: 'var(--text-muted)' }}>→ 32 → 16 →</span> <strong>{model?.latent_dim ?? latentDim}D</strong> Latent
            </span>
          </div>

          <div className="ml-meta-cell">
            <span className="ml-meta-label">Training Transactions</span>
            <span className="ml-meta-value">
              {model?.samples_count ? (
                <span><strong className="font-mono">{model.samples_count}</strong> raw transactions</span>
              ) : (
                <span style={{ color: 'var(--text-muted)' }}>Awaiting First Training Run</span>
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

        {/* Reconstruction Thresholds Grid */}
        {isTrained && model?.thresholds && (
          <div className="ml-metric-grid">
            <div className="ml-metric-box accent-vae">
              <div className="ml-metric-title">p95 Error (Medium)</div>
              <div className="ml-metric-num">{model.thresholds.p95?.toFixed(3) ?? '—'}</div>
              <div className="ml-metric-sub">95th percentile baseline cutoff</div>
            </div>

            <div className="ml-metric-box accent-vae">
              <div className="ml-metric-title">p97 Error (High)</div>
              <div className="ml-metric-num">{model.thresholds.p97?.toFixed(3) ?? '—'}</div>
              <div className="ml-metric-sub">97th percentile escalation threshold</div>
            </div>

            <div className="ml-metric-box accent-vae">
              <div className="ml-metric-title">p99 Error (Critical)</div>
              <div className="ml-metric-num" style={{ color: '#ef4444' }}>{model.thresholds.p99?.toFixed(3) ?? '—'}</div>
              <div className="ml-metric-sub">Top 1% extreme discrepancy</div>
            </div>

            <div className="ml-metric-box accent-vae">
              <div className="ml-metric-title">Final Loss</div>
              <div className="ml-metric-num">{model.final_loss ? model.final_loss.toFixed(4) : '—'}</div>
              <div className="ml-metric-sub">MSE + β·KL divergence loss</div>
            </div>
          </div>
        )}

        {/* Latent Space Projection Drawer */}
        {isTrained && (
          <div style={{ marginTop: '14px' }}>
            <Button
              variant="secondary"
              size="sm"
              onClick={handleToggleLatent}
              disabled={loadingLatent}
              style={{
                display: 'inline-flex',
                alignItems: 'center',
                gap: '6px',
                borderRadius: '7px',
              }}
            >
              <Eye size={14} />
              {showingLatent ? 'Hide 2D Latent Space Projection' : 'Inspect 2D Latent Space Projection'}
              {showingLatent ? <ChevronUp size={14} /> : <ChevronDown size={14} />}
            </Button>

            {showingLatent && latentData && (
              <div style={{ marginTop: '14px' }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '8px', fontSize: '12px' }}>
                  <span style={{ color: 'var(--text-secondary)' }}>
                    2D PCA projection of {latentData.points.length} transaction representations in latent space:
                  </span>
                  <div style={{ display: 'flex', gap: '14px' }}>
                    <span style={{ display: 'flex', alignItems: 'center', gap: '4px', color: '#3b82f6' }}>
                      <span style={{ width: '8px', height: '8px', borderRadius: '50%', background: '#3b82f6', display: 'inline-block' }} /> Normal Distribution
                    </span>
                    <span style={{ display: 'flex', alignItems: 'center', gap: '4px', color: '#ef4444' }}>
                      <span style={{ width: '8px', height: '8px', borderRadius: '50%', background: '#ef4444', display: 'inline-block', boxShadow: '0 0 6px #ef4444' }} /> Reconstruction Anomaly (&gt; p95)
                    </span>
                  </div>
                </div>

                <div className="latent-canvas">
                  {(() => {
                    const xs = latentData.points.map((p) => p.x);
                    const ys = latentData.points.map((p) => p.y);
                    const minX = Math.min(...xs, -1);
                    const maxX = Math.max(...xs, 1);
                    const minY = Math.min(...ys, -1);
                    const maxY = Math.max(...ys, 1);
                    const rangeX = maxX - minX || 1;
                    const rangeY = maxY - minY || 1;

                    return latentData.points.map((p, idx) => {
                      const leftPct = 10 + ((p.x - minX) / rangeX) * 80;
                      const topPct = 10 + ((p.y - minY) / rangeY) * 80;
                      return (
                        <div
                          key={idx}
                          className={`latent-dot ${p.is_anomaly ? 'anomaly' : 'normal'}`}
                          style={{ left: `${leftPct}%`, top: `${topPct}%` }}
                          title={`Tx: ${p.transaction_id} | Account: ${p.account_id} | Error: ${p.reconstruction_error} | ${p.is_anomaly ? 'FLAGGED ANOMALY' : 'NORMAL'}`}
                        />
                      );
                    });
                  })()}
                </div>
              </div>
            )}
          </div>
        )}
      </div>
    </Card>
  );
};
