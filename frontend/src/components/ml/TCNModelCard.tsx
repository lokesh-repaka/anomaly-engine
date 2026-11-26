import React, { useState } from 'react';
import {
  Play,
  Activity,
  History,
} from 'lucide-react';
import { Card } from '../ui/Card';
import { mlTcnApi } from '../../api/endpoints';
import { useToast } from '../../context/ToastContext';
import { formatDate } from '../../utils/formatters';
import type { TCNModelInfo } from '../../types';

interface TCNModelCardProps {
  model: TCNModelInfo | null;
  onRefresh: () => void;
}

export const TCNModelCard: React.FC<TCNModelCardProps> = ({ model, onRefresh }) => {
  const { success, error: toastError } = useToast();
  const [seqLen, setSeqLen] = useState<number>(10);
  const [epochs, setEpochs] = useState<number>(35);
  const [training, setTraining] = useState(false);

  const isTrained = model?.is_trained ?? false;

  const handleTrain = async () => {
    setTraining(true);
    try {
      await mlTcnApi.train(seqLen, epochs, false);
      success(
        'TCN Model Trained',
        'Temporal Convolutional Network retrained over rolling account histories.'
      );
      onRefresh();
    } catch (err: unknown) {
      toastError('Training Failed', (err as Error).message || 'Failed to train TCN model.');
    } finally {
      setTraining(false);
    }
  };

  return (
    <Card
      title={
        <div style={{ display: 'flex', alignItems: 'center', gap: '10px' }}>
          <span style={{ color: 'var(--text-primary)', fontWeight: 700 }}>Time-Series Temporal Convolutional Network</span>
          <span className="ml-tier-badge tier-tcn">Tier 8 · TCN Sequence</span>
        </div>
      }
      subtitle="Dilated causal 1D convolutions detecting multi-step staging & rapid velocity attacks"
      actions={
        <div className="ml-action-toolbar">
          {/* History Window Selector */}
          <select
            className="ml-select"
            value={seqLen}
            onChange={(e) => setSeqLen(Number(e.target.value))}
            title="Rolling transaction sequence window depth"
          >
            <option value={5}>⏱️ Depth: 5 Tx Window</option>
            <option value={10}>⏱️ Depth: 10 Tx Window</option>
            <option value={20}>⏱️ Depth: 20 Tx Window</option>
            <option value={30}>⏱️ Depth: 30 Tx Window</option>
          </select>

          {/* Upgraded Train Button */}
          <button
            className="ml-train-btn btn-tcn"
            onClick={handleTrain}
            disabled={training}
          >
            <Play size={14} className={training ? 'animate-spin' : ''} />
            {training ? 'Training...' : 'Train TCN Model'}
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
                  <span style={{ color: '#22d3ee' }}>Active & Trained ({model?.model_version})</span>
                </>
              ) : (
                <>
                  <span className="ml-beacon-dot waiting" />
                  <span style={{ color: 'var(--text-muted)' }}>Ready for Sequence Training</span>
                </>
              )}
            </span>
          </div>

          <div className="ml-meta-cell">
            <span className="ml-meta-label">Temporal Window Depth</span>
            <span className="ml-meta-value font-mono">
              <strong>{model?.seq_len ?? seqLen}</strong> transactions per account
            </span>
          </div>

          <div className="ml-meta-cell">
            <span className="ml-meta-label">Detection Specialty</span>
            <span className="ml-meta-value" style={{ fontSize: '12px', color: '#67e8f9' }}>
              Micro-deposits, velocity bursts & staged probing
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
        {isTrained && (
          <div className="ml-metric-grid">
            <div className="ml-metric-box accent-tcn">
              <div className="ml-metric-title">Accounts Trained</div>
              <div className="ml-metric-num">{model?.accounts_trained ?? 0}</div>
              <div className="ml-metric-sub">Accounts with sequence depth</div>
            </div>

            <div className="ml-metric-box accent-tcn">
              <div className="ml-metric-title">Sequence Windows</div>
              <div className="ml-metric-num">{model?.sequences_count ?? 0}</div>
              <div className="ml-metric-sub">Causal sliding windows extracted</div>
            </div>

            <div className="ml-metric-box accent-tcn">
              <div className="ml-metric-title">Validation Accuracy</div>
              <div className="ml-metric-num">
                {model?.metrics?.accuracy ? `${(model.metrics.accuracy * 100).toFixed(1)}%` : '—'}
              </div>
              <div className="ml-metric-sub">Sequence classification score</div>
            </div>

            <div className="ml-metric-box accent-tcn">
              <div className="ml-metric-title">Training Loss</div>
              <div className="ml-metric-num">{model?.metrics?.loss?.toFixed(4) ?? '—'}</div>
              <div className="ml-metric-sub">BCE with focal weighting</div>
            </div>
          </div>
        )}
      </div>
    </Card>
  );
};
