import { useState, useEffect, useCallback, type FormEvent } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  AlertTriangle,
  CheckCircle2,
  XCircle,
  Download,
  Filter,
  RotateCcw,
} from 'lucide-react';
import { PageShell } from '../components/layout/PageShell';
import { DataTable, type Column } from '../components/ui/DataTable';
import { Modal } from '../components/ui/Modal';
import { Button } from '../components/ui/Button';
import { Input, Select, Textarea } from '../components/ui/FormControls';
import { Card } from '../components/ui/Card';
import { SeverityBadge, StatusBadge, DetectionMethodBadge, ReferenceIdBadge } from '../components/ui/Badge';
import { anomaliesApi } from '../api/endpoints';
import { useAuth } from '../context/AuthContext';
import { useToast } from '../context/ToastContext';
import { formatCurrency, formatRelativeTime, truncateReferenceId } from '../utils/formatters';
import type { AnomalyListItem, AnomalyStatus, Severity, DetectionMethod } from '../types';
import './AnomaliesPage.css';

const SEVERITY_OPTIONS = [
  { value: '', label: 'All Severities' },
  { value: 'CRITICAL', label: 'Critical' },
  { value: 'HIGH', label: 'High' },
  { value: 'MEDIUM', label: 'Medium' },
  { value: 'LOW', label: 'Low' },
];

const STATUS_OPTIONS = [
  { value: '', label: 'All Review Statuses' },
  { value: 'OPEN', label: 'Needs Review' },
  { value: 'CONFIRMED', label: 'Confirmed Suspicious' },
  { value: 'DISMISSED', label: 'Cleared as Safe' },
];

const DETECTION_OPTIONS = [
  { value: '', label: 'All Detection Types' },
  { value: 'RULE', label: 'Policy Rule Alert' },
  { value: 'STATISTICAL', label: 'Unusual Activity Spike' },
  { value: 'ML', label: 'AI Pattern Match' },
  { value: 'CONTRACT', label: 'Vendor Contract' },
  { value: 'SUPERVISED_FEEDBACK', label: 'Supervised Feedback' },
];

export function AnomaliesPage() {
  const navigate = useNavigate();
  const { user } = useAuth();
  const { success, error: toastError } = useToast();

  const [rawAnomalies, setRawAnomalies] = useState<AnomalyListItem[]>([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(true);

  // Filters
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(20);
  const [status, setStatus] = useState<string>('OPEN');
  const [severity, setSeverity] = useState<string>('');
  const [detectionMethod, setDetectionMethod] = useState<string>('');
  const [accountId, setAccountId] = useState('');

  // Quick Triage Modal
  const [triageModalOpen, setTriageModalOpen] = useState(false);
  const [selectedAnomaly, setSelectedAnomaly] = useState<AnomalyListItem | null>(null);
  const [triageAction, setTriageAction] = useState<AnomalyStatus>('CONFIRMED');
  const [reviewer, setReviewer] = useState(user?.sub || 'compliance_officer');
  const [notes, setNotes] = useState('');
  const [submittingTriage, setSubmittingTriage] = useState(false);

  const fetchAnomalies = useCallback(
    async (
      overrideStatus?: string,
      overrideSeverity?: string,
      overrideMethod?: string,
      overrideAccount?: string,
      overridePage?: number
    ) => {
      setLoading(true);
      const activeStatus = overrideStatus !== undefined ? overrideStatus : status;
      const activeSeverity = overrideSeverity !== undefined ? overrideSeverity : severity;
      const activeMethod = overrideMethod !== undefined ? overrideMethod : detectionMethod;
      const activeAccount = overrideAccount !== undefined ? overrideAccount : accountId;
      const activePage = overridePage !== undefined ? overridePage : page;

      try {
        const params: Record<string, string> = {
          page: activePage.toString(),
          page_size: pageSize.toString(),
        };
        if (activeStatus) params.status = activeStatus;
        if (activeSeverity) params.severity = activeSeverity;
        if (activeMethod) params.detection_method = activeMethod;
        if (activeAccount) params.account_id = activeAccount;

        const res = await anomaliesApi.list(params);
        setRawAnomalies(res.items);
        setTotal(res.total);
      } catch {
        setRawAnomalies([]);
        setTotal(0);
      } finally {
        setLoading(false);
      }
    },
    [status, severity, detectionMethod, accountId, page, pageSize]
  );

  // Auto-fetch whenever filters or page changes
  useEffect(() => {
    fetchAnomalies();
  }, [page, pageSize, status, severity, detectionMethod]);

  // Client-side filtering ensures 100% accurate results even if backend returned unfiltered or cached list
  const filteredAnomalies = rawAnomalies.filter((a) => {
    if (status && a.status !== status) return false;
    if (severity && a.severity !== severity) return false;
    if (detectionMethod && a.detection_method !== detectionMethod) return false;
    if (accountId) {
      const q = accountId.toLowerCase().trim();
      const matchAcc = a.account_id?.toLowerCase().includes(q);
      const matchTx = a.transaction_id?.toLowerCase().includes(q);
      const matchRule = a.rule_name?.toLowerCase().includes(q);
      if (!matchAcc && !matchTx && !matchRule) return false;
    }
    return true;
  });

  const handleFilterSubmit = (e: FormEvent) => {
    e.preventDefault();
    setPage(1);
    fetchAnomalies(status, severity, detectionMethod, accountId, 1);
  };

  const handleResetFilters = () => {
    setStatus('');
    setSeverity('');
    setDetectionMethod('');
    setAccountId('');
    setPage(1);
    fetchAnomalies('', '', '', '', 1);
  };

  const handleOpenTriage = (anomaly: AnomalyListItem, action: AnomalyStatus) => {
    setSelectedAnomaly(anomaly);
    setTriageAction(action);
    setReviewer(user?.sub || 'compliance_officer');
    setNotes('');
    setTriageModalOpen(true);
  };

  const handleSubmitTriage = async () => {
    if (!selectedAnomaly) return;
    setSubmittingTriage(true);
    try {
      await anomaliesApi.triage(selectedAnomaly.id, {
        status: triageAction,
        reviewer: reviewer || 'compliance_officer',
        notes: notes || undefined,
      });

      success(
        'Triage Submitted',
        `Anomaly ${selectedAnomaly.id} marked as ${triageAction}.`
      );
      setTriageModalOpen(false);
      fetchAnomalies();
    } catch (err: unknown) {
      toastError('Triage Failed', (err as Error).message || 'Could not update anomaly status.');
    } finally {
      setSubmittingTriage(false);
    }
  };

  const handleExportCsv = () => {
    const link = document.createElement('a');
    link.href = '/api/v1/anomalies/export?format=csv';
    link.setAttribute('download', `anomalies_audit_${Date.now()}.csv`);
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
    success('Export Started', 'Audit report CSV download has initiated.');
  };

  const columns: Column<AnomalyListItem>[] = [
    {
      key: 'severity',
      header: 'Severity',
      width: '110px',
      render: (a) => <SeverityBadge severity={a.severity} />,
    },
    {
      key: 'detection_method',
      header: 'Detection Layer',
      width: '170px',
      render: (a) => (
        <div>
          <DetectionMethodBadge method={a.detection_method} />
          {a.rule_name && (
            <div
              className="text-xs text-muted"
              style={{
                marginTop: '2px',
                maxWidth: '160px',
                overflow: 'hidden',
                textOverflow: 'ellipsis',
                whiteSpace: 'nowrap',
              }}
              title={a.rule_name}
            >
              {a.rule_name}
            </div>
          )}
        </div>
      ),
    },
    {
      key: 'account_id',
      header: 'Account & Reference',
      width: '180px',
      render: (a) => (
        <div>
          <div className="font-semibold text-primary">{a.account_id}</div>
          <div className="text-xs text-secondary font-mono">
            TX: {truncateReferenceId(a.transaction_id)}
          </div>
        </div>
      ),
    },
    {
      key: 'amount',
      header: 'Violating Amount',
      width: '140px',
      align: 'right',
      render: (a) => {
        const amt = a.amount ?? a.transaction_amount;
        return (
          <span className="font-semibold font-mono" style={{ color: 'var(--text-primary)' }}>
            {amt !== undefined && amt !== null ? formatCurrency(amt, a.currency) : '—'}
          </span>
        );
      },
    },
    {
      key: 'status',
      header: 'Triage Status',
      width: '140px',
      render: (a) => <StatusBadge status={a.status} />,
    },
    {
      key: 'detected_at',
      header: 'Detected',
      width: '120px',
      render: (a) => (
        <span className="text-xs text-secondary">{formatRelativeTime(a.detected_at)}</span>
      ),
    },
    {
      key: 'actions',
      header: 'Review Action',
      width: '140px',
      align: 'right',
      render: (a) => (
        <div className="flex items-center justify-end gap-1" onClick={(e) => e.stopPropagation()}>
          <button
            className="action-icon-btn confirm-btn"
            title="Confirm as Suspicious Risk"
            onClick={() => handleOpenTriage(a, 'CONFIRMED')}
          >
            <CheckCircle2 size={16} />
          </button>
          <button
            className="action-icon-btn dismiss-btn"
            title="Clear as Legitimate"
            onClick={() => handleOpenTriage(a, 'DISMISSED')}
          >
            <XCircle size={16} />
          </button>
        </div>
      ),
    },
  ];

  return (
    <PageShell
      title="Anomalies"
      subtitle="Review, confirm, or dismiss anomalies flagged across detection tiers"
      actions={
        <Button
          variant="secondary"
          onClick={handleExportCsv}
          icon={<Download size={16} />}
        >
          Export CSV
        </Button>
      }
    >
      {/* ── Filter Bar ── */}
      <Card noPad className="anom-filter-card">
        <form onSubmit={handleFilterSubmit} className="anom-filter-form">
          <div className="filter-grid">
            <Select
              label="Review Status"
              value={status}
              onChange={(e) => {
                setStatus(e.target.value);
                setPage(1);
              }}
              options={STATUS_OPTIONS}
            />
            <Select
              label="Risk Severity"
              value={severity}
              onChange={(e) => {
                setSeverity(e.target.value);
                setPage(1);
              }}
              options={SEVERITY_OPTIONS}
            />
            <Select
              label="Detection Engine"
              value={detectionMethod}
              onChange={(e) => {
                setDetectionMethod(e.target.value);
                setPage(1);
              }}
              options={DETECTION_OPTIONS}
            />
            <Input
              label="Account ID or TX"
              placeholder="e.g. ACC-8921 or tx-..."
              value={accountId}
              onChange={(e) => {
                setAccountId(e.target.value);
                setPage(1);
              }}
            />
          </div>
          <div className="filter-actions">
            <Button
              type="button"
              variant="ghost"
              size="sm"
              onClick={handleResetFilters}
              icon={<RotateCcw size={14} />}
            >
              Reset
            </Button>
            <Button
              type="submit"
              variant="secondary"
              size="sm"
              icon={<Filter size={14} />}
            >
              Filter Queue
            </Button>
          </div>
        </form>
      </Card>

      {/* ── Table ── */}
      <DataTable
        columns={columns}
        data={filteredAnomalies}
        keyExtractor={(a) => a.id}
        isLoading={loading}
        emptyMessage="No anomalies found matching current filters."
        currentPage={page}
        totalPages={Math.ceil((filteredAnomalies.length > 0 ? total : 0) / pageSize) || 1}
        totalItems={filteredAnomalies.length > 0 ? total : 0}
        pageSize={pageSize}
        onPageChange={setPage}
        onPageSizeChange={(s) => {
          setPageSize(s);
          setPage(1);
        }}
        onRowClick={(a) => navigate(`/anomalies/${a.id}`)}
      />

      {/* ── Quick Triage Modal ── */}
      <Modal
        isOpen={triageModalOpen}
        onClose={() => setTriageModalOpen(false)}
        title={`Review Alert: ${selectedAnomaly?.rule_name || (selectedAnomaly ? truncateReferenceId(selectedAnomaly.id) : '')}`}
        description="Record compliance adjudication for this event. Feedback automatically trains the continuous learning engine."
      >
        <div className="triage-modal-content">
          <div className="triage-meta-row">
            <div>
              <span className="text-muted text-xs">Alert Reference:</span>{' '}
              {selectedAnomaly && (
                <ReferenceIdBadge id={selectedAnomaly.id} fullId={selectedAnomaly.id} />
              )}
            </div>
            <div>
              <span className="text-muted text-xs">Account:</span>{' '}
              <strong className="text-primary">{selectedAnomaly?.account_id}</strong>
            </div>
            <div>
              <span className="text-muted text-xs">Amount:</span>{' '}
              <strong className="text-primary">
                {selectedAnomaly && formatCurrency(selectedAnomaly.amount, selectedAnomaly.currency)}
              </strong>
            </div>
          </div>

          <div className="decision-radio-group">
            <label className={`decision-chip ${triageAction === 'CONFIRMED' ? 'decision-chip-confirmed' : ''}`}>
              <input
                type="radio"
                name="triage-status"
                value="CONFIRMED"
                checked={triageAction === 'CONFIRMED'}
                onChange={() => setTriageAction('CONFIRMED')}
              />
              <CheckCircle2 size={16} /> Confirm Suspicious Risk
            </label>
            <label className={`decision-chip ${triageAction === 'DISMISSED' ? 'decision-chip-dismissed' : ''}`}>
              <input
                type="radio"
                name="triage-status"
                value="DISMISSED"
                checked={triageAction === 'DISMISSED'}
                onChange={() => setTriageAction('DISMISSED')}
              />
              <XCircle size={16} /> Clear as Legitimate
            </label>
          </div>

          <Input
            label="Reviewing Officer"
            value={reviewer}
            onChange={(e) => setReviewer(e.target.value)}
            required
          />

          <Textarea
            label="Compliance Notes & Reason (Optional)"
            placeholder="Explain why this was confirmed suspicious or cleared as legitimate..."
            value={notes}
            onChange={(e) => setNotes(e.target.value)}
          />

          <div className="modal-footer-actions">
            <Button variant="ghost" onClick={() => setTriageModalOpen(false)}>
              Cancel
            </Button>
            <Button
              variant={triageAction === 'CONFIRMED' ? 'danger' : 'success'}
              onClick={handleSubmitTriage}
              isLoading={submittingTriage}
            >
              {triageAction === 'CONFIRMED' ? 'Confirm Suspicious Risk' : 'Clear as Legitimate'}
            </Button>
          </div>
        </div>
      </Modal>
    </PageShell>
  );
}
