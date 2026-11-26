import { useState, useEffect, type FormEvent } from 'react';
import { Plus, Trash2, Globe } from 'lucide-react';
import { PageShell } from '../components/layout/PageShell';
import { DataTable, type Column } from '../components/ui/DataTable';
import { Modal } from '../components/ui/Modal';
import { Button } from '../components/ui/Button';
import { Input, Select } from '../components/ui/FormControls';
import { SeverityBadge } from '../components/ui/Badge';
import { webhooksApi } from '../api/endpoints';
import { useToast } from '../context/ToastContext';
import { formatDate } from '../utils/formatters';
import type { Webhook, Severity } from '../types';
import './WebhooksPage.css';

const SEVERITIES: { value: Severity; label: string }[] = [
  { value: 'LOW', label: 'All Incidents (Low & Above)' },
  { value: 'MEDIUM', label: 'Moderate & Severe Risks (Medium & Above)' },
  { value: 'HIGH', label: 'High & Critical Threats Only' },
  { value: 'CRITICAL', label: 'Critical Incidents Only' },
];

const ALERT_EVENT_LABELS: Record<string, string> = {
  ANOMALY_DETECTED: 'New Threat Detected',
  ANOMALY_CONFIRMED: 'Confirmed Risk Alert',
  ANOMALY_DISMISSED: 'Cleared Incident Update',
};

export function WebhooksPage() {
  const { success, error: toastError } = useToast();

  const [webhooks, setWebhooks] = useState<Webhook[]>([]);
  const [loading, setLoading] = useState(true);

  // Modal State
  const [modalOpen, setModalOpen] = useState(false);
  const [targetUrl, setTargetUrl] = useState('');
  const [minSeverity, setMinSeverity] = useState<Severity>('HIGH');
  const [secret, setSecret] = useState('');
  const [submitting, setSubmitting] = useState(false);

  const fetchWebhooks = async () => {
    setLoading(true);
    try {
      const res = await webhooksApi.list();
      setWebhooks(res.items);
    } catch {
      setWebhooks([]);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchWebhooks();
  }, []);

  const handleCreateWebhook = async (e: FormEvent) => {
    e.preventDefault();
    if (!targetUrl.trim()) {
      toastError('Validation Error', 'Target destination URL is required.');
      return;
    }

    setSubmitting(true);
    try {
      await webhooksApi.create({
        url: targetUrl,
        events: ['ANOMALY_DETECTED', 'ANOMALY_CONFIRMED'],
        min_severity: minSeverity,
        secret: secret || undefined,
      });
      success('Alert Channel Connected', `Notifications configured for ${targetUrl}`);
      setModalOpen(false);
      setTargetUrl('');
      setSecret('');
      fetchWebhooks();
    } catch (err: unknown) {
      toastError('Connection Failed', (err as Error).message || 'Unable to connect alert channel.');
    } finally {
      setSubmitting(false);
    }
  };

  const handleDeleteWebhook = async (wh: Webhook) => {
    if (!window.confirm(`Disconnect alert channel destination ${wh.url}?`)) return;
    try {
      await webhooksApi.delete(wh.id);
      success('Channel Disconnected', 'Alert destination removed successfully.');
      fetchWebhooks();
    } catch (err: unknown) {
      toastError('Action Failed', (err as Error).message || 'Could not disconnect alert channel.');
    }
  };

  const columns: Column<Webhook>[] = [
    {
      key: 'url',
      header: 'Alert Destination / Channel',
      width: '340px',
      render: (w) => (
        <div className="flex items-center gap-2">
          <Globe size={15} className="text-secondary" />
          <span className="font-mono text-xs text-primary truncate" style={{ maxWidth: '320px' }}>
            {w.url}
          </span>
        </div>
      ),
    },
    {
      key: 'events',
      header: 'Subscribed Alert Types',
      width: '240px',
      render: (w) => (
        <div className="flex flex-wrap gap-1">
          {(w.events || ['ANOMALY_DETECTED']).map((e) => (
            <span key={e} className="event-tag">
              {ALERT_EVENT_LABELS[e] || e.replace(/_/g, ' ')}
            </span>
          ))}
        </div>
      ),
    },
    {
      key: 'min_severity',
      header: 'Trigger Sensitivity',
      width: '150px',
      render: (w) => <SeverityBadge severity={w.min_severity} />,
    },
    {
      key: 'is_active',
      header: 'Connection Status',
      width: '130px',
      render: (w) => (
        <span className={w.is_active ? 'badge-active' : 'badge-expired'}>
          {w.is_active ? 'Connected' : 'Paused'}
        </span>
      ),
    },
    {
      key: 'created_at',
      header: 'Connected Date',
      width: '130px',
      render: (w) => (
        <span className="text-xs text-secondary">{formatDate(w.created_at)}</span>
      ),
    },
    {
      key: 'actions',
      header: 'Actions',
      width: '80px',
      align: 'right',
      render: (w) => (
        <button
          className="action-icon-btn delete-btn"
          title="Disconnect alert channel"
          onClick={() => handleDeleteWebhook(w)}
        >
          <Trash2 size={14} />
        </button>
      ),
    },
  ];

  return (
    <PageShell
      title="Webhooks & Alerts"
      subtitle="Configure HTTP webhook endpoints for real-time anomaly alerts"
      actions={
        <Button variant="primary" onClick={() => setModalOpen(true)} icon={<Plus size={16} />}>
          Add Webhook
        </Button>
      }
    >
      <DataTable
        columns={columns}
        data={webhooks}
        keyExtractor={(w) => w.id}
        emptyMessage="No webhooks configured yet. Add a webhook endpoint to receive notifications."
        isLoading={loading}
      />

      <Modal
        isOpen={modalOpen}
        onClose={() => setModalOpen(false)}
        title="Add Webhook Endpoint"
        description="AnomalyEngine will dispatch real-time incident alerts to your webhook URL."
      >
        <form onSubmit={handleCreateWebhook} className="webhook-form">
          <Input
            label="Notification Destination URL"
            type="url"
            placeholder="https://your-security-platform.com/alerts"
            value={targetUrl}
            onChange={(e) => setTargetUrl(e.target.value)}
            required
            helper="The secure endpoint where threat notifications will be sent"
          />

          <Select
            label="Alert Threshold (Minimum Risk Level)"
            value={minSeverity}
            onChange={(e) => setMinSeverity(e.target.value as Severity)}
            options={SEVERITIES}
          />

          <Input
            label="Security Verification Secret (Optional)"
            type="password"
            placeholder="Optional verification token for payload signing"
            value={secret}
            onChange={(e) => setSecret(e.target.value)}
            helper="Used to verify HMAC-SHA256 signature on outgoing webhook payloads"
          />

          <div className="modal-footer-actions">
            <Button variant="ghost" type="button" onClick={() => setModalOpen(false)}>
              Cancel
            </Button>
            <Button variant="primary" type="submit" isLoading={submitting}>
              Connect Channel
            </Button>
          </div>
        </form>
      </Modal>
    </PageShell>
  );
}
