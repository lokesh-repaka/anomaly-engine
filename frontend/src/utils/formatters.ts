import type { Severity, AnomalyStatus, DetectionMethod, RuleType, JobStatus } from '../types';

export function formatCurrency(amount?: number | null, currency = 'USD'): string {
  if (amount === null || amount === undefined) return '$0.00';
  return new Intl.NumberFormat('en-US', { style: 'currency', currency }).format(amount);
}

export function formatNumber(n: number): string {
  return new Intl.NumberFormat('en-US').format(n);
}

export function formatPercent(n: number | null): string {
  if (n === null || n === undefined) return '—';
  return `${(n * 100).toFixed(1)}%`;
}

export function formatDate(iso?: string | null): string {
  if (!iso) return '—';
  return new Date(iso).toLocaleDateString('en-US', {
    month: 'short',
    day: 'numeric',
    year: 'numeric',
  });
}

export function formatDateTime(iso?: string | null): string {
  if (!iso) return '—';
  return new Date(iso).toLocaleString('en-US', {
    month: 'short',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  });
}

export function timeAgo(iso?: string | null): string {
  if (!iso) return '—';
  const seconds = Math.floor((Date.now() - new Date(iso).getTime()) / 1000);
  if (seconds < 60) return `${Math.max(seconds, 0)}s ago`;
  const minutes = Math.floor(seconds / 60);
  if (minutes < 60) return `${minutes}m ago`;
  const hours = Math.floor(minutes / 60);
  if (hours < 24) return `${hours}h ago`;
  const days = Math.floor(hours / 24);
  return `${days}d ago`;
}

export const formatRelativeTime = timeAgo;

export function truncateId(id: string): string {
  return id.slice(0, 8) + '…';
}

export function truncateReferenceId(ref?: string | null): string {
  if (!ref) return '—';
  // If it's already short and readable (e.g. TXN-001, REF-12), show as-is
  if (ref.length <= 14) return ref;
  // If it has a prefix like TXN- followed by long uuid
  if (ref.includes('-') && ref.length > 20) {
    const parts = ref.split('-');
    if (parts.length > 2) {
      return `${parts[0]}-${parts[1].slice(0, 4)}…${parts[parts.length - 1].slice(-4)}`;
    }
  }
  // Standard long ID: first 8 + ellipsis + last 4
  return `${ref.slice(0, 8)}…${ref.slice(-4)}`;
}

export const CLIENT_STATUS_LABELS: Record<AnomalyStatus, string> = {
  OPEN: 'Needs Review',
  CONFIRMED: 'Confirmed Risk',
  DISMISSED: 'Cleared (Safe)',
};

export const CLIENT_STATUS_DESCRIPTIONS: Record<AnomalyStatus, string> = {
  OPEN: 'Pending investigation by compliance team',
  CONFIRMED: 'Validated as genuine financial anomaly or fraud risk',
  DISMISSED: 'Verified as legitimate, authorized transaction',
};

export const CLIENT_DETECTION_LABELS: Record<DetectionMethod, string> = {
  RULE: 'Policy Rule Alert',
  STATISTICAL: 'Unusual Activity Spike',
  ML: 'Isolation Forest (Tier 3)',
  CONTRACT: 'Vendor Contract',
  SUPERVISED_FEEDBACK: 'Supervised Feedback (Tier 4)',
  GBM: 'Gradient Boosted Trees (Tier 5)',
  VAE: 'Deep VAE Outlier (Tier 6)',
  GRAPH: 'Graph Network (Tier 7)',
  TCN: 'Time-Series TCN (Tier 8)',
  JEV: 'Laya/Jev AI (Tier 0)',
};

export const CLIENT_DETECTION_DESCRIPTIONS: Record<DetectionMethod, string> = {
  RULE: 'Triggered deterministic threshold or duplicate policy constraint',
  STATISTICAL: 'Unusual spike exceeding normal account spending baseline',
  ML: 'Behavioral AI model detected unfamiliar anomaly pattern',
  CONTRACT: 'Exceeded negotiated vendor contract pricing or volume terms',
  SUPERVISED_FEEDBACK: 'Supervised machine learning model trained on historical compliance decisions',
  GBM: 'Gradient boosted decision trees trained on multi-dimensional tabular signals',
  VAE: 'Variational autoencoder detected extreme latent reconstruction discrepancy',
  GRAPH: 'GraphSAGE flagged circular payment flow, money mule, or high-degree network hub',
  TCN: 'Temporal convolutional network detected rapid velocity attack or multi-step staging',
  JEV: 'Autonomous semantic decision engine evaluation',
};

export const SEVERITY_ORDER: Record<Severity, number> = {
  CRITICAL: 0,
  HIGH: 1,
  MEDIUM: 2,
  LOW: 3,
};

export const SEVERITY_COLORS: Record<Severity, string> = {
  CRITICAL: 'var(--severity-critical)',
  HIGH: 'var(--severity-high)',
  MEDIUM: 'var(--severity-medium)',
  LOW: 'var(--severity-low)',
};

export const STATUS_COLORS: Record<AnomalyStatus, string> = {
  OPEN: 'var(--status-open)',
  CONFIRMED: 'var(--status-confirmed)',
  DISMISSED: 'var(--status-dismissed)',
};

export const DETECTION_COLORS: Record<DetectionMethod, string> = {
  RULE: 'var(--detection-rule)',
  STATISTICAL: 'var(--detection-statistical)',
  ML: 'var(--detection-ml)',
  CONTRACT: 'var(--detection-contract)',
  SUPERVISED_FEEDBACK: 'var(--detection-supervised)',
  GBM: '#10b981',
  VAE: '#8b5cf6',
  GRAPH: '#ec4899',
  TCN: '#06b6d4',
  JEV: '#f59e0b',
};

export const RULE_TYPE_COLORS: Record<RuleType, string> = {
  THRESHOLD: '#3b82f6',
  DUPLICATE: '#8b5cf6',
  FREQUENCY: '#06b6d4',
  STATISTICAL: '#f59e0b',
  CONTRACT: '#10b981',
};

export const JOB_STATUS_COLORS: Record<JobStatus, string> = {
  PENDING: 'var(--text-muted)',
  PROCESSING: 'var(--accent-primary)',
  COMPLETED: 'var(--accent-success)',
  FAILED: 'var(--accent-danger)',
};
