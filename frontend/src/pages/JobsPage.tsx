import { useState, useEffect } from 'react';
import {
  RotateCw,
  Search,
  CheckCircle2,
  AlertCircle,
  Loader2,
  ChevronDown,
  ChevronUp,
  FileCheck,
  ShieldAlert,
  Clock,
  Layers,
} from 'lucide-react';
import { PageShell } from '../components/layout/PageShell';
import { Card } from '../components/ui/Card';
import { Button } from '../components/ui/Button';
import { Input } from '../components/ui/FormControls';
import { ReferenceIdBadge } from '../components/ui/Badge';
import { jobsApi } from '../api/endpoints';
import { useToast } from '../context/ToastContext';
import { formatRelativeTime } from '../utils/formatters';
import type { Job } from '../types';
import './JobsPage.css';

const OPERATION_TYPE_LABELS: Record<string, { label: string }> = {
  CSV_UPLOAD: { label: 'CSV Upload' },
  HISTORICAL_REEVALUATION: { label: 'Historical Re-evaluation' },
  ML_RETRAIN: { label: 'Model Retrain' },
};

export function JobsPage() {
  const { error: toastError } = useToast();

  const [jobs, setJobs] = useState<Job[]>([]);
  const [loading, setLoading] = useState(false);
  const [autoRefresh, setAutoRefresh] = useState(true);
  const [searchJobId, setSearchJobId] = useState('');
  const [expandedJobId, setExpandedJobId] = useState<string | null>(null);

  // Poll recent jobs saved in localStorage
  useEffect(() => {
    async function pollTrackedJobs() {
      const saved = localStorage.getItem('recent_job_ids');
      const localIds: string[] = saved ? JSON.parse(saved) : [];

      if (localIds.length === 0) {
        setJobs([]);
        return;
      }

      const fetched: Job[] = [];
      for (const id of localIds) {
        try {
          const j = await jobsApi.get(id);
          fetched.push(j);
        } catch {
          // Job not found or expired from Redis
        }
      }
      setJobs(fetched);
    }

    pollTrackedJobs();

    if (autoRefresh) {
      const timer = setInterval(pollTrackedJobs, 5000);
      return () => clearInterval(timer);
    }
  }, [autoRefresh]);

  const handleSearchJob = async () => {
    const trimmed = searchJobId.trim();
    if (!trimmed) return;
    setLoading(true);
    try {
      const j = await jobsApi.get(trimmed);
      setJobs((prev) => [j, ...prev.filter((x) => x.id !== j.id)]);
      setExpandedJobId(j.id);

      // Save found job to localStorage
      const saved = localStorage.getItem('recent_job_ids');
      const localIds: string[] = saved ? JSON.parse(saved) : [];
      if (!localIds.includes(trimmed)) {
        localStorage.setItem('recent_job_ids', JSON.stringify([trimmed, ...localIds].slice(0, 20)));
      }
    } catch {
      toastError('Job Not Found', `No job found with ID '${trimmed}'.`);
    } finally {
      setLoading(false);
    }
  };

  const getStatusBadge = (status: string) => {
    switch (status) {
      case 'COMPLETED':
        return (
          <span className="job-badge job-badge-completed">
            <CheckCircle2 size={12} /> Completed
          </span>
        );
      case 'PROCESSING':
        return (
          <span className="job-badge job-badge-processing">
            <Loader2 size={12} className="animate-spin" /> Processing
          </span>
        );
      case 'FAILED':
        return (
          <span className="job-badge job-badge-failed">
            <AlertCircle size={12} /> Failed
          </span>
        );
      default:
        return <span className="job-badge job-badge-pending">Queued</span>;
    }
  };

  const renderSummaryCards = (summary?: Record<string, unknown>) => {
    if (!summary || Object.keys(summary).length === 0) {
      return (
        <div className="job-summary-empty text-secondary text-xs">
          Job is in progress. Results will appear once completed.
        </div>
      );
    }

    const cards: { label: string; val: string | number; icon?: React.ReactNode; color?: string }[] = [];

    if (summary.rows_processed !== undefined) {
      cards.push({
        label: 'Rows Processed',
        val: Number(summary.rows_processed).toLocaleString(),
        icon: <FileCheck size={14} />,
      });
    }
    if (summary.valid_records !== undefined) {
      cards.push({
        label: 'Valid Records',
        val: Number(summary.valid_records).toLocaleString(),
        color: 'var(--accent-success)',
      });
    }
    if (summary.anomalies_flagged !== undefined || summary.anomalies_detected !== undefined) {
      const val = summary.anomalies_flagged ?? summary.anomalies_detected;
      cards.push({
        label: 'Anomalies Flagged',
        val: Number(val).toLocaleString(),
        icon: <ShieldAlert size={14} />,
        color: Number(val) > 0 ? 'var(--accent-warning)' : 'var(--text-primary)',
      });
    }
    if (summary.batches_total !== undefined && summary.batches_completed !== undefined) {
      cards.push({
        label: 'Batches Completed',
        val: `${summary.batches_completed} / ${summary.batches_total}`,
        icon: <Layers size={14} />,
      });
    }
    if (summary.duration_seconds !== undefined) {
      cards.push({
        label: 'Duration',
        val: `${summary.duration_seconds}s`,
        icon: <Clock size={14} />,
      });
    }

    // Fallback for any other custom fields
    Object.entries(summary).forEach(([k, v]) => {
      if (
        ['rows_processed', 'valid_records', 'anomalies_flagged', 'anomalies_detected', 'batches_total', 'batches_completed', 'duration_seconds'].includes(k)
      ) {
        return;
      }
      cards.push({
        label: k.replace(/_/g, ' ').replace(/\b\w/g, (c) => c.toUpperCase()),
        val: typeof v === 'object' ? JSON.stringify(v) : String(v),
      });
    });

    return (
      <div className="job-kpi-grid">
        {cards.map((c, i) => (
          <div key={i} className="job-kpi-item">
            <div className="job-kpi-label flex items-center gap-1">
              {c.icon}
              <span>{c.label}</span>
            </div>
            <div className="job-kpi-val" style={{ color: c.color }}>
              {c.val}
            </div>
          </div>
        ))}
      </div>
    );
  };

  return (
    <PageShell
      title="Background Jobs"
      subtitle="Track batch imports, re-evaluation tasks, and model retraining jobs"
      actions={
        <div className="flex items-center gap-3">
          <label className="auto-refresh-toggle">
            <input
              type="checkbox"
              checked={autoRefresh}
              onChange={(e) => setAutoRefresh(e.target.checked)}
            />
            <RotateCw size={13} className={autoRefresh ? 'animate-spin' : ''} />
            <span>Auto-refresh (5s)</span>
          </label>
        </div>
      }
    >
      {/* ── Lookup bar ── */}
      <Card noPad className="job-search-card">
        <div className="job-search-form">
          <Input
            placeholder="Search by Job ID (e.g. 550e8400-e29b-41d4-a716-446655440000)..."
            value={searchJobId}
            onChange={(e) => setSearchJobId(e.target.value)}
            className="job-search-input"
          />
          <Button
            variant="secondary"
            onClick={handleSearchJob}
            isLoading={loading}
            icon={<Search size={16} />}
          >
            Lookup Job
          </Button>
        </div>
      </Card>

      {/* ── Jobs Table ── */}
      <Card noPad>
        <div className="recent-table-wrapper">
          <table className="recent-table">
            <thead>
              <tr>
                <th style={{ width: '220px' }}>Job ID</th>
                <th>Job Type</th>
                <th>Status</th>
                <th style={{ width: '180px' }}>Progress</th>
                <th>Started</th>
                <th>Completed</th>
                <th style={{ width: '40px' }}></th>
              </tr>
            </thead>
            <tbody>
              {jobs.length === 0 ? (
                <tr>
                  <td colSpan={7} className="text-center text-muted" style={{ padding: '36px' }}>
                    No background jobs tracked yet. Jobs appear here when you run CSV imports or trigger re-evaluations.
                  </td>
                </tr>
              ) : (
                jobs.map((job) => {
                  const isExpanded = expandedJobId === job.id;
                  const opInfo = OPERATION_TYPE_LABELS[job.job_type] || {
                    label: job.job_type.replace(/_/g, ' '),
                  };

                  return (
                    <tr key={job.id} style={{ display: 'contents' }}>
                      <tr
                        className="cursor-pointer"
                        onClick={() => setExpandedJobId(isExpanded ? null : job.id)}
                      >
                        <td>
                          <ReferenceIdBadge id={job.id} />
                        </td>
                        <td>
                          <span className="job-type-pill">{opInfo.label}</span>
                        </td>
                        <td>{getStatusBadge(job.status)}</td>
                        <td>
                          <div className="job-progress-container">
                            <div className="job-progress-track">
                              <div
                                className="job-progress-fill"
                                style={{ width: `${job.progress_pct}%` }}
                              />
                            </div>
                            <span className="font-mono text-xs">{job.progress_pct}%</span>
                          </div>
                        </td>
                        <td className="text-xs text-secondary">{formatRelativeTime(job.created_at)}</td>
                        <td className="text-xs text-secondary">
                          {job.completed_at ? formatRelativeTime(job.completed_at) : '—'}
                        </td>
                        <td>
                          {isExpanded ? <ChevronUp size={16} /> : <ChevronDown size={16} />}
                        </td>
                      </tr>
                      {isExpanded && (
                        <tr className="expanded-job-row">
                          <td colSpan={7}>
                            <div className="job-summary-card">
                              <div className="job-summary-header">
                                <span className="job-summary-title">
                                  Job Details & Summary
                                </span>
                                <span className="text-xs text-muted font-mono">
                                  Job ID: {job.id}
                                </span>
                              </div>
                              {renderSummaryCards(job.result_summary)}
                            </div>
                          </td>
                        </tr>
                      )}
                    </tr>
                  );
                })
              )}
            </tbody>
          </table>
        </div>
      </Card>
    </PageShell>
  );
}
