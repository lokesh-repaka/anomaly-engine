import React, { useState, useEffect } from 'react';
import {
  Play,
  Share2,
  RefreshCw,
  GitFork,
  Radio,
} from 'lucide-react';
import { Card } from '../ui/Card';
import { mlGraphApi } from '../../api/endpoints';
import { useToast } from '../../context/ToastContext';
import { formatDate } from '../../utils/formatters';
import type { GraphModelInfo, GraphTopologyStats } from '../../types';

interface GraphModelCardProps {
  model: GraphModelInfo | null;
  onRefresh: () => void;
}

export const GraphModelCard: React.FC<GraphModelCardProps> = ({ model, onRefresh }) => {
  const { success, error: toastError } = useToast();
  const [lookbackDays, setLookbackDays] = useState<number>(7);
  const [training, setTraining] = useState(false);
  const [topology, setTopology] = useState<GraphTopologyStats | null>(null);
  const [loadingTopology, setLoadingTopology] = useState(false);

  const isTrained = model?.is_trained ?? false;

  const fetchTopology = async () => {
    setLoadingTopology(true);
    try {
      const data = await mlGraphApi.topology();
      setTopology(data);
    } catch {
      // Topology is supplementary
    } finally {
      setLoadingTopology(false);
    }
  };

  useEffect(() => {
    fetchTopology();
  }, []);

  const handleTrain = async () => {
    setTraining(true);
    try {
      await mlGraphApi.train(lookbackDays, 30, false);
      success(
        'Graph Model Trained',
        'GraphSAGE neural network retrained across account-merchant graph.'
      );
      fetchTopology();
      onRefresh();
    } catch (err: unknown) {
      toastError('Training Failed', (err as Error).message || 'Failed to train Graph model.');
    } finally {
      setTraining(false);
    }
  };

  return (
    <Card
      title={
        <div style={{ display: 'flex', alignItems: 'center', gap: '10px' }}>
          <span style={{ color: 'var(--text-primary)', fontWeight: 700 }}>Graph Neural Network</span>
          <span className="ml-tier-badge tier-graph">Tier 7 · GraphSAGE</span>
        </div>
      }
      subtitle="Structural network fraud, circular payment cycles & money mule detection"
      actions={
        <div className="ml-action-toolbar">
          {/* Lookback Selector */}
          <select
            className="ml-select"
            value={lookbackDays}
            onChange={(e) => setLookbackDays(Number(e.target.value))}
            title="Graph historical transaction lookback window"
          >
            <option value={3}>🗓️ Window: 3 Days</option>
            <option value={7}>🗓️ Window: 7 Days</option>
            <option value={14}>🗓️ Window: 14 Days</option>
            <option value={30}>🗓️ Window: 30 Days</option>
          </select>

          {/* Upgraded Train Button */}
          <button
            className="ml-train-btn btn-graph"
            onClick={handleTrain}
            disabled={training}
          >
            <Play size={14} className={training ? 'animate-spin' : ''} />
            {training ? 'Training...' : 'Train Graph Model'}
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
                  <span style={{ color: '#f472b6' }}>Active & Trained ({model?.model_version})</span>
                </>
              ) : (
                <>
                  <span className="ml-beacon-dot waiting" />
                  <span style={{ color: 'var(--text-muted)' }}>Ready to Build Graph</span>
                </>
              )}
            </span>
          </div>

          <div className="ml-meta-cell">
            <span className="ml-meta-label">Graph Coverage</span>
            <span className="ml-meta-value">
              <strong className="font-mono">{topology?.account_nodes ?? 0}</strong> accounts across <strong className="font-mono">{topology?.total_edges ?? 0}</strong> edges
            </span>
          </div>

          <div className="ml-meta-cell">
            <span className="ml-meta-label">Mule Loop Status</span>
            <span className="ml-meta-value">
              {topology && topology.circular_loops_detected > 0 ? (
                <span style={{ color: '#ef4444', fontWeight: 700 }}>
                  🚨 {topology.circular_loops_detected} Loops Detected
                </span>
              ) : (
                <span style={{ color: '#10b981' }}>✓ Clean Topology (0 Cycles)</span>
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

        {/* Live Network Topology Summary */}
        {topology && (
          <div style={{ marginTop: '8px' }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '10px' }}>
              <span style={{ fontSize: '12px', fontWeight: 600, color: 'var(--text-secondary)', display: 'flex', alignItems: 'center', gap: '6px' }}>
                <Share2 size={14} /> Live Transaction Network Topology & Node Degrees:
              </span>
              <button
                onClick={fetchTopology}
                disabled={loadingTopology}
                style={{
                  background: 'rgba(255, 255, 255, 0.05)',
                  border: '1px solid rgba(255, 255, 255, 0.1)',
                  borderRadius: '5px',
                  padding: '3px 8px',
                  color: 'var(--text-secondary)',
                  cursor: 'pointer',
                  fontSize: '11px',
                  display: 'flex',
                  alignItems: 'center',
                  gap: '5px',
                }}
              >
                <RefreshCw size={11} className={loadingTopology ? 'animate-spin' : ''} /> Refresh Topology
              </button>
            </div>

            <div className="topology-grid">
              <div className="topology-item">
                <div className="topology-item-title">Total Nodes</div>
                <div className="topology-item-val">{topology.total_nodes}</div>
              </div>
              <div className="topology-item">
                <div className="topology-item-title">Total Edges</div>
                <div className="topology-item-val">{topology.total_edges}</div>
              </div>
              <div className="topology-item">
                <div className="topology-item-title">Accounts</div>
                <div className="topology-item-val">{topology.account_nodes}</div>
              </div>
              <div className="topology-item">
                <div className="topology-item-title">Merchants</div>
                <div className="topology-item-val">{topology.merchant_nodes}</div>
              </div>
              <div className="topology-item">
                <div className="topology-item-title">Circular Loops</div>
                <div className="topology-item-val" style={{ color: topology.circular_loops_detected > 0 ? '#ef4444' : '#10b981' }}>
                  {topology.circular_loops_detected}
                </div>
              </div>
              <div className="topology-item">
                <div className="topology-item-title">Avg Degree</div>
                <div className="topology-item-val">{topology.avg_degree}</div>
              </div>
            </div>

            {topology.high_degree_hubs && topology.high_degree_hubs.length > 0 && (
              <div style={{ marginTop: '12px', fontSize: '12px' }}>
                <div style={{ color: 'var(--text-muted)', marginBottom: '6px' }}>Identified High-Degree Network Hubs:</div>
                <div style={{ display: 'flex', flexWrap: 'wrap', gap: '8px' }}>
                  {topology.high_degree_hubs.map((hub, idx) => (
                    <span
                      key={idx}
                      style={{
                        padding: '4px 10px',
                        borderRadius: '6px',
                        background: 'rgba(236, 72, 153, 0.1)',
                        border: '1px solid rgba(236, 72, 153, 0.25)',
                        color: '#f472b6',
                        fontFamily: 'monospace',
                        fontSize: '11px',
                        display: 'flex',
                        alignItems: 'center',
                        gap: '6px',
                      }}
                    >
                      <GitFork size={12} />
                      <strong>{hub.node}</strong> (deg: {hub.degree}, vol: ${Number(hub.volume).toLocaleString()})
                    </span>
                  ))}
                </div>
              </div>
            )}
          </div>
        )}
      </div>
    </Card>
  );
};
