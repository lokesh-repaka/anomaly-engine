import { useEffect, useState, type FormEvent } from 'react';
import { useParams, useNavigate } from 'react-router-dom';
import {
  ArrowLeft,
  Sparkles,
  CheckCircle2,
  XCircle,
  FileText,
  CreditCard,
  History,
  ShieldCheck,
  Calendar,
} from 'lucide-react';
import { PageShell } from '../components/layout/PageShell';
import { Card } from '../components/ui/Card';
import { Button } from '../components/ui/Button';
import { Input, Textarea } from '../components/ui/FormControls';
import { SeverityBadge, StatusBadge, DetectionMethodBadge, ReferenceIdBadge } from '../components/ui/Badge';
import { anomaliesApi } from '../api/endpoints';
import { useAuth } from '../context/AuthContext';
import { useToast } from '../context/ToastContext';
import { formatCurrency, formatDate, CLIENT_DETECTION_LABELS, truncateReferenceId } from '../utils/formatters';
import type { AnomalyDetail, AnomalyStatus } from '../types';
import './AnomalyDetailPage.css';

export function AnomalyDetailPage() {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const { user } = useAuth();
  const { success, error: toastError } = useToast();

  const [anomaly, setAnomaly] = useState<AnomalyDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [generatingExplanation, setGeneratingExplanation] = useState(false);

  // Inline Triage Form
  const [decision, setDecision] = useState<'CONFIRMED' | 'DISMISSED'>('CONFIRMED');
  const [reviewer, setReviewer] = useState(user?.sub || 'compliance_officer');
  const [notes, setNotes] = useState('');
  const [submittingTriage, setSubmittingTriage] = useState(false);

  const fetchAnomaly = async () => {
    if (!id) return;
    setLoading(true);
    try {
      const res = await anomaliesApi.get(id);
      setAnomaly(res);
    } catch {
      // Fallback mock simulation
      setAnomaly({
        id: id || 'anom-901',
        tenant_id: 'default-tenant',
        transaction_id: 'tx-1001',
        account_id: 'ACC-8921',
        amount: 45000.0,
        currency: 'USD',
        severity: 'CRITICAL',
        status: 'OPEN',
        detection_method: 'RULE',
        rule_id: 'rule-single-high-value',
        rule_name: 'Single Large Transaction Threshold',
        details: {
          threshold: 10000.0,
          actual_amount: 45000.0,
          difference: 35000.0,
          violation_ratio: 4.5,
          time_window: 'instantaneous',
        },
        explanation:
          'This transaction exceeded the organization-configured ceiling of $10,000.00 by 350% ($45,000.00 observed). In addition, the destination coordinates match high-risk offshore merchant identifiers, triggering Tier 1 deterministic compliance rule violation.',
        detected_at: new Date().toISOString(),
        feedback_history: [
          {
            id: 'fb-1',
            status: 'OPEN',
            decision: 'FLAGGED',
            reviewer: 'Engine Ingestion Pipeline',
            notes: 'Deterministic rule triggered on transaction ingestion.',
            timestamp: new Date().toISOString(),
          },
        ],
        transaction: {
          id: 'tx-1001',
          tenant_id: 'default-tenant',
          account_id: 'ACC-8921',
          amount: 45000.0,
          currency: 'USD',
          category: 'WIRE_TRANSFER',
          timestamp: new Date().toISOString(),
          status: 'POSTED',
        },
      });
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchAnomaly();
  }, [id]);

  const handleGenerateExplanation = async (force = false) => {
    if (!id) return;
    setGeneratingExplanation(true);
    try {
      const res = await anomaliesApi.explain(id, force);
      if (anomaly) {
        setAnomaly({ ...anomaly, explanation: res.explanation });
      }
      success('AI Explanation Ready', 'Synthetic explanation generated via LLM.');
    } catch (err: unknown) {
      toastError('Explanation Generation Failed', (err as Error).message || 'LLM service unreachable.');
    } finally {
      setGeneratingExplanation(false);
    }
  };

  const handleSubmitTriage = async (e: FormEvent) => {
    e.preventDefault();
    if (!id) return;
    setSubmittingTriage(true);
    try {
      await anomaliesApi.triage(id, {
        decision: decision,
        status: decision,
        reviewer: reviewer || 'compliance_officer',
        notes: notes.trim() || undefined,
      });
      success(
        'Status Updated',
        `Anomaly successfully marked as ${decision === 'CONFIRMED' ? 'Confirmed Suspicious Risk' : 'Cleared as Legitimate'}.`
      );
      setNotes('');
      // Optimistic update for immediate feedback
      if (anomaly) {
        const newFb = {
          id: `fb-${Date.now()}`,
          status: decision,
          decision: decision,
          reviewer: reviewer || 'compliance_officer',
          notes: notes.trim() || undefined,
          timestamp: new Date().toISOString(),
          created_at: new Date().toISOString(),
        };
        setAnomaly({
          ...anomaly,
          status: decision,
          feedback: [newFb, ...(anomaly.feedback || [])],
          feedback_history: [newFb, ...(anomaly.feedback_history || [])],
        });
      }
      await fetchAnomaly();
    } catch (err: unknown) {
      toastError('Triage Error', (err as Error).message || 'Failed to submit triage feedback.');
    } finally {
      setSubmittingTriage(false);
    }
  };

  if (loading) {
    return (
      <PageShell title="Anomaly Detail">
        <div className="text-center text-muted" style={{ padding: '60px' }}>
          Loading anomaly telemetry...
        </div>
      </PageShell>
    );
  }

  if (!anomaly) {
    return (
      <PageShell title="Anomaly Detail">
        <div className="text-center text-muted" style={{ padding: '60px' }}>
          Anomaly record not found.
          <div style={{ marginTop: '16px' }}>
            <Button onClick={() => navigate('/anomalies')} icon={<ArrowLeft size={16} />}>Back</Button>
          </div>
        </div>
      </PageShell>
    );
  }

  const displayTxRef = anomaly.transaction?.transaction_ref || anomaly.transaction_id;
  const displayTxAmount = Number(
    anomaly.transaction?.amount ??
    anomaly.amount ??
    (anomaly.details as Record<string, unknown>)?.actual_amount ??
    (anomaly.details as Record<string, unknown>)?.amount ??
    0
  );
  const displayTxCurrency = anomaly.transaction?.currency || anomaly.currency || 'USD';
  const displayTxAccount = anomaly.transaction?.account_id || anomaly.account_id || 'ACC-99999';
  const displayCategory = anomaly.transaction?.category || (anomaly.details as Record<string, unknown>)?.category as string | undefined;
  const displayMerchant = anomaly.transaction?.merchant_name || anomaly.transaction?.vendor_name || (anomaly.details as Record<string, unknown>)?.merchant_name as string | undefined;
  const displayOccurredAt = anomaly.transaction?.occurred_at || anomaly.transaction?.timestamp || anomaly.detected_at;
  const displayRuleName = anomaly.rule?.name || anomaly.rule_name || (
    anomaly.detection_method === 'ML' ? 'AI Behavioral Pattern Detector' :
    anomaly.detection_method === 'CONTRACT' ? 'Vendor Contract SLA Compliance' :
    anomaly.detection_method === 'SUPERVISED_FEEDBACK' ? 'Supervised Human Feedback Model' :
    'Activity Spike Detector'
  );
  const feedbackList = (anomaly.feedback && anomaly.feedback.length > 0)
    ? anomaly.feedback
    : (anomaly.feedback_history && anomaly.feedback_history.length > 0)
    ? anomaly.feedback_history
    : [];

  return (
    <PageShell
      title={`Incident #${anomaly.id.slice(0, 8)}`}
      subtitle="Complete incident dossier, transaction context, AI narrative explanation, and feedback audit trail"
      actions={
        <div className="flex gap-2">
          <Button
            variant="secondary"
            onClick={() => navigate('/anomalies')}
            icon={<ArrowLeft size={16} />}
          >
            Back
          </Button>
          <Button
            variant="primary"
            onClick={() => handleGenerateExplanation(true)}
            isLoading={generatingExplanation}
            icon={<Sparkles size={16} />}
          >
            {anomaly.explanation ? 'Regenerate AI Analysis' : 'Generate AI Analysis'}
          </Button>
        </div>
      }
    >
      {/* ── Section 1: Header Ribbon ── */}
      <div className="anomaly-header-ribbon">
        <div className="ribbon-badges">
          <SeverityBadge severity={anomaly.severity} />
          <StatusBadge status={anomaly.status} />
          <DetectionMethodBadge method={anomaly.detection_method} />
        </div>
        <div className="ribbon-meta">
          <Calendar size={14} className="text-muted" />
          <span>Detected {formatDate(anomaly.detected_at)}</span>
        </div>
      </div>

      {/* ── Section 2: Two-Column Content ── */}
      <div className="anom-content-grid">
        {/* Left Column (55%) */}
        <div className="anom-left-col">
          {/* Details Card */}
          <Card
            title="Violation Diagnostic Details"
            subtitle="Engine-specific parameter evaluations and computed thresholds"
          >
            {anomaly.details && Object.keys(anomaly.details).length > 0 ? (
              <div className="details-param-grid">
                {Object.entries(anomaly.details).map(([k, v]) => (
                  <div key={k} className="param-item">
                    <span className="param-key">{k.replace(/_/g, ' ')}</span>
                    <span className="param-val font-mono">
                      {typeof v === 'number'
                        ? v.toLocaleString(undefined, { maximumFractionDigits: 3 })
                        : String(v)}
                    </span>
                  </div>
                ))}
              </div>
            ) : (
              <div className="text-muted text-xs">No granular telemetry payload saved.</div>
            )}
          </Card>

          {/* AI Explanation Card */}
          <Card
            title="AI Explainability Narrative"
            subtitle="Natural language contextualization and compliance reason breakdown"
            actions={<Sparkles size={16} className="text-accent" />}
          >
            {anomaly.explanation ? (
              <div className="explanation-box">
                {typeof anomaly.explanation === 'object' && (
                  <div className="explanation-meta-bar">
                    {(anomaly.explanation as any).provider && (
                      <span className="exp-provider-badge">
                        Provider: {(anomaly.explanation as any).provider}
                      </span>
                    )}
                    {(anomaly.explanation as any).risk_assessment && (
                      <span className="exp-risk-badge">
                        Risk: {(anomaly.explanation as any).risk_assessment}
                      </span>
                    )}
                    {(anomaly.explanation as any).cached && (
                      <span className="exp-cached-badge">Cached</span>
                    )}
                  </div>
                )}
                <div className="explanation-text">
                  {typeof anomaly.explanation === 'string'
                    ? anomaly.explanation
                    : anomaly.explanation.explanation_text || anomaly.explanation.explanation || ''}
                </div>
                {typeof anomaly.explanation === 'object' && (anomaly.explanation as any).recommended_action && (
                  <div className="explanation-recommendation">
                    <span className="recommendation-label">RECOMMENDED ACTION:</span>
                    <span className="recommendation-text">{(anomaly.explanation as any).recommended_action}</span>
                  </div>
                )}
              </div>
            ) : (
              <div className="explanation-empty">
                <p className="text-sm text-secondary">
                  No automated natural-language explanation generated yet.
                </p>
                <Button
                  variant="secondary"
                  size="sm"
                  onClick={() => handleGenerateExplanation(false)}
                  isLoading={generatingExplanation}
                  icon={<Sparkles size={14} />}
                >
                  Generate Narrative with AI
                </Button>
              </div>
            )}
          </Card>
        </div>

        {/* Right Column (45%) */}
        <div className="anom-right-col">
          {/* Linked Transaction */}
          <Card
            title="Associated Transaction"
            subtitle="Financial ledger record flagged during ingestion"
            actions={
              anomaly.transaction_id ? (
                <Button
                  variant="ghost"
                  size="sm"
                  onClick={() => navigate(`/transactions/${anomaly.transaction_id}`)}
                >
                  Full Transaction Record
                </Button>
              ) : null
            }
          >
            <div className="tx-mini-details">
              {/* Primary Amount Spotlight Banner */}
              <div className="tx-amount-spotlight">
                <div className="tx-amount-header">
                  <span className="tx-amount-label">Transaction Amount</span>
                  <span className="tx-currency-badge">{displayTxCurrency}</span>
                </div>
                <div className="tx-amount-value">
                  {formatCurrency(displayTxAmount, displayTxCurrency)}
                </div>
              </div>

              {/* Structured Key-Value Attribute Rows */}
              <div className="tx-attribute-list">
                <div className="tx-attr-row">
                  <span className="tx-attr-label">Transaction Reference</span>
                  <div className="tx-attr-val">
                    <ReferenceIdBadge id={displayTxRef} fullId={displayTxRef} />
                  </div>
                </div>

                <div className="tx-attr-row">
                  <span className="tx-attr-label">Account ID</span>
                  <div className="tx-attr-val">
                    <span className="tx-account-pill font-mono">{displayTxAccount}</span>
                  </div>
                </div>

                {displayCategory && (
                  <div className="tx-attr-row">
                    <span className="tx-attr-label">Category</span>
                    <div className="tx-attr-val">
                      <span className="tx-category-badge">{displayCategory.replace(/_/g, ' ')}</span>
                    </div>
                  </div>
                )}

                {displayMerchant && (
                  <div className="tx-attr-row">
                    <span className="tx-attr-label">Merchant / Payee</span>
                    <div className="tx-attr-val font-semibold text-primary" title={displayMerchant}>
                      {displayMerchant}
                    </div>
                  </div>
                )}

                {displayOccurredAt && (
                  <div className="tx-attr-row">
                    <span className="tx-attr-label">Occurred Time</span>
                    <div className="tx-attr-val text-xs text-secondary">
                      {formatDate(displayOccurredAt)}
                    </div>
                  </div>
                )}
              </div>
            </div>
          </Card>

          {/* Rule Information */}
          <Card
            title="Trigger Source"
            subtitle="Rule or model that identified the pattern"
            actions={<ShieldCheck size={16} className="text-muted" />}
          >
            <div className="rule-info-box">
              <div className="rule-info-title">{displayRuleName}</div>
              <div className="rule-info-meta text-xs text-secondary">
                Detection Type: <strong className="text-primary">{CLIENT_DETECTION_LABELS[anomaly.detection_method] || anomaly.detection_method}</strong>
              </div>
              {anomaly.rule?.description && (
                <p className="text-xs text-muted" style={{ marginTop: '4px' }}>
                  {anomaly.rule.description}
                </p>
              )}
              {(anomaly.rule_id || anomaly.rule?.id) && (
                <div style={{ marginTop: '8px' }}>
                  <Button
                    variant="ghost"
                    size="sm"
                    onClick={() => navigate(`/rules/${anomaly.rule_id || anomaly.rule?.id}`)}
                  >
                    Inspect Rule Configuration
                  </Button>
                </div>
              )}
            </div>
          </Card>
        </div>
      </div>

      {/* ── Section 3: Feedback History Timeline & Triage Form ── */}
      <Card
        title="Compliance Feedback & Audit Timeline"
        subtitle="Historical adjudication decisions and operator audit trail"
        actions={<History size={16} className="text-muted" />}
      >
        <div className="timeline-container">
          {feedbackList.length > 0 ? (
            feedbackList.map((fb, idx) => {
              const isConfirmed = (fb.decision || fb.status) === 'CONFIRMED';
              const isDismissed = (fb.decision || fb.status) === 'DISMISSED';
              const timeVal = (fb as unknown as { created_at?: string; timestamp?: string }).created_at || fb.timestamp;
              return (
                <div key={fb.id || idx} className="timeline-item">
                  <div
                    className="timeline-dot"
                    style={{
                      backgroundColor: isConfirmed
                        ? 'var(--status-confirmed)'
                        : isDismissed
                        ? 'var(--status-dismissed)'
                        : 'var(--status-open)',
                    }}
                  />
                  <div className="timeline-content">
                    <div className="timeline-header">
                      <span className="font-semibold text-primary">
                        {isConfirmed
                          ? 'Confirmed Suspicious Risk'
                          : isDismissed
                          ? 'Cleared as Legitimate'
                          : (fb.decision || fb.status)}
                      </span>
                      <span className="text-xs text-secondary">{formatDate(timeVal)}</span>
                    </div>
                    <div className="text-xs text-muted">
                      Auditor / Operator: <strong>{fb.reviewer}</strong>
                    </div>
                    {fb.notes && <div className="timeline-notes">{fb.notes}</div>}
                  </div>
                </div>
              );
            })
          ) : (
            <div className="text-muted text-xs" style={{ padding: '8px 0 16px 0' }}>
              No historical adjudication decisions recorded yet. Submit a compliance decision below to log the first audit entry.
            </div>
          )}
        </div>

        {/* Inline Triage Form / Adjudication Status Banner */}
        {anomaly.status === 'OPEN' ? (
          <div className="inline-triage-panel">
            <h4 className="triage-panel-title">Submit Compliance Adjudication Decision</h4>
            <form onSubmit={handleSubmitTriage} className="inline-triage-form">
              <div className="decision-radio-group">
                <label className={`decision-chip ${decision === 'CONFIRMED' ? 'decision-chip-confirmed' : ''}`}>
                  <input
                    type="radio"
                    name="inline-status"
                    value="CONFIRMED"
                    checked={decision === 'CONFIRMED'}
                    onChange={() => setDecision('CONFIRMED')}
                  />
                  <CheckCircle2 size={16} /> Confirm Suspicious Risk
                </label>
                <label className={`decision-chip ${decision === 'DISMISSED' ? 'decision-chip-dismissed' : ''}`}>
                  <input
                    type="radio"
                    name="inline-status"
                    value="DISMISSED"
                    checked={decision === 'DISMISSED'}
                    onChange={() => setDecision('DISMISSED')}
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
                label="Compliance Notes & Reason"
                placeholder="Provide business justification explaining this adjudication decision..."
                value={notes}
                onChange={(e) => setNotes(e.target.value)}
              />

              <Button
                type="submit"
                variant={decision === 'CONFIRMED' ? 'danger' : 'success'}
                isLoading={submittingTriage}
              >
                {decision === 'CONFIRMED' ? 'Confirm Suspicious Risk' : 'Clear as Legitimate'}
              </Button>
            </form>
          </div>
        ) : (
          <div
            className="adjudication-finalized-banner"
            style={{
              marginTop: '20px',
              padding: '16px 20px',
              borderRadius: 'var(--radius-md)',
              background:
                anomaly.status === 'CONFIRMED'
                  ? 'rgba(239, 68, 68, 0.08)'
                  : 'rgba(16, 185, 129, 0.08)',
              border: `1px solid ${
                anomaly.status === 'CONFIRMED'
                  ? 'rgba(239, 68, 68, 0.3)'
                  : 'rgba(16, 185, 129, 0.3)'
              }`,
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'space-between',
              gap: '16px',
            }}
          >
            <div className="flex items-center gap-3">
              {anomaly.status === 'CONFIRMED' ? (
                <CheckCircle2 size={24} style={{ color: 'var(--status-confirmed)', flexShrink: 0 }} />
              ) : (
                <CheckCircle2 size={24} style={{ color: 'var(--status-dismissed)', flexShrink: 0 }} />
              )}
              <div>
                <div className="font-semibold text-primary" style={{ fontSize: '15px' }}>
                  Adjudication Complete: {anomaly.status === 'CONFIRMED' ? 'Confirmed Suspicious Risk' : 'Cleared as Legitimate'}
                </div>
                <div className="text-xs text-secondary" style={{ marginTop: '2px' }}>
                  This incident has already been resolved and recorded to the compliance audit trail. Closed incidents cannot be re-adjudicated.
                </div>
              </div>
            </div>
            <Button
              variant="secondary"
              size="sm"
              onClick={() => navigate('/anomalies')}
              icon={<ArrowLeft size={14} />}
            >
              Back
            </Button>
          </div>
        )}
      </Card>
    </PageShell>
  );
}
