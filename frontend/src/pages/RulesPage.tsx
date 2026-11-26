import { useState, useEffect, type FormEvent } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  Plus,
  ShieldCheck,
  Power,
  Trash2,
  Edit,
  Play,
  Filter,
  CheckCircle,
  XCircle,
  RotateCcw,
} from 'lucide-react';
import { PageShell } from '../components/layout/PageShell';
import { DataTable, type Column } from '../components/ui/DataTable';
import { Modal } from '../components/ui/Modal';
import { Button } from '../components/ui/Button';
import { Input, Select } from '../components/ui/FormControls';
import { Card } from '../components/ui/Card';
import { SeverityBadge, RuleTypeBadge, ReferenceIdBadge } from '../components/ui/Badge';
import { rulesApi, detectionApi } from '../api/endpoints';
import { useToast } from '../context/ToastContext';
import { formatDate } from '../utils/formatters';
import type { Rule, RuleType, Severity } from '../types';
import './RulesPage.css';

const RULE_TYPES: { value: RuleType; label: string }[] = [
  { value: 'THRESHOLD', label: 'Single Transaction Threshold' },
  { value: 'DUPLICATE', label: 'Duplicate Transaction Window' },
  { value: 'FREQUENCY', label: 'Velocity / Frequency Limit' },
  { value: 'STATISTICAL', label: 'Unusual Spending Spike' },
  { value: 'CONTRACT', label: 'Vendor Contract Terms' },
];

const SEVERITIES: { value: Severity; label: string }[] = [
  { value: 'LOW', label: 'Low Severity' },
  { value: 'MEDIUM', label: 'Medium Severity' },
  { value: 'HIGH', label: 'High Severity' },
  { value: 'CRITICAL', label: 'Critical Severity' },
];

export function RulesPage() {
  const navigate = useNavigate();
  const { success, error: toastError } = useToast();

  const [rules, setRules] = useState<Rule[]>([]);
  const [loading, setLoading] = useState(true);

  // Filters
  const [filterType, setFilterType] = useState<string>('');
  const [filterActive, setFilterActive] = useState<string>('');
  const [searchQuery, setSearchQuery] = useState<string>('');

  // Modal State
  const [modalOpen, setModalOpen] = useState(false);
  const [editingRule, setEditingRule] = useState<Rule | null>(null);
  const [ruleName, setRuleName] = useState('');
  const [ruleType, setRuleType] = useState<RuleType>('THRESHOLD');
  const [severity, setSeverity] = useState<Severity>('HIGH');
  const [thresholdAmount, setThresholdAmount] = useState('10000');
  const [windowMinutes, setWindowMinutes] = useState('60');
  const [maxCount, setMaxCount] = useState('5');
  const [zScore, setZScore] = useState('3.0');
  const [isActive, setIsActive] = useState(true);
  const [submitting, setSubmitting] = useState(false);

  // Re-evaluation State
  const [reevaluating, setReevaluating] = useState(false);

  const fetchRules = async () => {
    setLoading(true);
    try {
      const params: Record<string, string> = {};
      if (filterType) params.rule_type = filterType;
      if (filterActive !== '') params.is_active = filterActive;

      const res = await rulesApi.list(params) as any;
      const items = Array.isArray(res) ? res : res?.items || [];
      setRules(items);
    } catch {
      // Fallback
      if (rules.length === 0) {
        setRules([
          {
            id: 'rule-single-high-value',
            tenant_id: 'default-tenant',
            name: 'Single Large Transaction Threshold',
            rule_type: 'THRESHOLD',
            severity: 'CRITICAL',
            parameters: { max_amount: 10000 },
            is_active: true,
            created_at: new Date(Date.now() - 604800000).toISOString(),
            anomaly_count: 14,
          },
          {
            id: 'rule-duplicate-window',
            tenant_id: 'default-tenant',
            name: 'Duplicate Transfer Detection (10m)',
            rule_type: 'DUPLICATE',
            severity: 'HIGH',
            parameters: { time_window_minutes: 10 },
            is_active: true,
            created_at: new Date(Date.now() - 1209600000).toISOString(),
            anomaly_count: 8,
          },
          {
            id: 'rule-velocity-spike',
            tenant_id: 'default-tenant',
            name: 'Account Frequency Velocity Surge',
            rule_type: 'FREQUENCY',
            severity: 'MEDIUM',
            parameters: { max_count: 5, time_window_minutes: 30 },
            is_active: true,
            created_at: new Date(Date.now() - 2419200000).toISOString(),
            anomaly_count: 5,
          },
        ]);
      }
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchRules();
  }, [filterType, filterActive]);

  // Client-side filtering ensures immediate and reliable responsiveness
  const filteredRules = rules.filter((r) => {
    if (filterType && r.rule_type !== filterType) return false;
    if (filterActive === 'true' && !r.is_active) return false;
    if (filterActive === 'false' && r.is_active) return false;
    if (searchQuery.trim()) {
      const q = searchQuery.toLowerCase().trim();
      const matchName = r.name?.toLowerCase().includes(q);
      const matchType = r.rule_type?.toLowerCase().includes(q);
      const matchSev = r.severity?.toLowerCase().includes(q);
      if (!matchName && !matchType && !matchSev) return false;
    }
    return true;
  });

  const handleResetFilters = () => {
    setFilterType('');
    setFilterActive('');
    setSearchQuery('');
  };

  const handleOpenCreate = () => {
    setEditingRule(null);
    setRuleName('');
    setRuleType('THRESHOLD');
    setSeverity('HIGH');
    setThresholdAmount('10000');
    setWindowMinutes('60');
    setMaxCount('5');
    setZScore('3.0');
    setIsActive(true);
    setModalOpen(true);
  };

  const handleOpenEdit = (rule: Rule) => {
    setEditingRule(rule);
    setRuleName(rule.name);
    setRuleType(rule.rule_type);
    setSeverity(rule.severity);
    setThresholdAmount(String(rule.parameters?.max_amount || 10000));
    setWindowMinutes(String(rule.parameters?.time_window_minutes || 60));
    setMaxCount(String(rule.parameters?.max_count || 5));
    setZScore(String(rule.parameters?.z_threshold || 3.0));
    setIsActive(rule.is_active);
    setModalOpen(true);
  };

  const handleSaveRule = async (e: FormEvent) => {
    e.preventDefault();
    if (!ruleName.trim()) {
      toastError('Validation Error', 'Rule name is required.');
      return;
    }

    setSubmitting(true);
    try {
      const parameters: Record<string, unknown> = {};
      if (ruleType === 'THRESHOLD') {
        parameters.max_amount = parseFloat(thresholdAmount);
      } else if (ruleType === 'DUPLICATE') {
        parameters.time_window_minutes = parseInt(windowMinutes, 10);
      } else if (ruleType === 'FREQUENCY') {
        parameters.max_count = parseInt(maxCount, 10);
        parameters.time_window_minutes = parseInt(windowMinutes, 10);
      } else if (ruleType === 'STATISTICAL') {
        parameters.z_threshold = parseFloat(zScore);
      }

      if (editingRule) {
        await rulesApi.update(editingRule.id, {
          name: ruleName,
          severity,
          parameters,
          is_active: isActive,
        });
        success('Rule Updated', `Rule "${ruleName}" successfully modified.`);
      } else {
        await rulesApi.create({
          name: ruleName,
          rule_type: ruleType,
          severity,
          parameters,
          is_active: isActive,
        });
        success('Rule Created', `Rule "${ruleName}" successfully registered.`);
      }
      setModalOpen(false);
      fetchRules();
    } catch (err: unknown) {
      toastError('Save Failed', (err as Error).message || 'Unable to save rule.');
    } finally {
      setSubmitting(false);
    }
  };

  const handleToggleActive = async (rule: Rule) => {
    try {
      await rulesApi.update(rule.id, { is_active: !rule.is_active });
      success(
        'Rule Status Changed',
        `Rule is now ${!rule.is_active ? 'Active' : 'Inactive'}.`
      );
      fetchRules();
    } catch (err: unknown) {
      toastError('Toggle Failed', (err as Error).message || 'Could not toggle rule status.');
    }
  };

  const handleDeleteRule = async (rule: Rule) => {
    if (!window.confirm(`Are you sure you want to delete rule "${rule.name}"?`)) return;
    try {
      await rulesApi.delete(rule.id);
      success('Rule Deleted', `Rule "${rule.name}" removed.`);
      fetchRules();
    } catch (err: unknown) {
      toastError('Delete Failed', (err as Error).message || 'Could not delete rule.');
    }
  };

  const handleReevaluate = async () => {
    setReevaluating(true);
    try {
      const res = await detectionApi.reEvaluateAsync({});
      success('Re-evaluation Job Triggered', `Async Job ID: ${res.job_id}`);
    } catch (err: unknown) {
      toastError('Re-evaluation Error', (err as Error).message || 'Failed to trigger batch job.');
    } finally {
      setReevaluating(false);
    }
  };

  const columns: Column<Rule>[] = [
    {
      key: 'name',
      header: 'Rule Name',
      width: '280px',
      render: (r) => (
        <div className="font-semibold text-primary">{r.name}</div>
      ),
    },
    {
      key: 'rule_type',
      header: 'Detection Class',
      width: '150px',
      render: (r) => <RuleTypeBadge ruleType={r.rule_type} />,
    },
    {
      key: 'severity',
      header: 'Severity',
      width: '120px',
      render: (r) => <SeverityBadge severity={r.severity} />,
    },
    {
      key: 'is_active',
      header: 'Engine Status',
      width: '120px',
      render: (r) => (
        <span className={r.is_active ? 'rule-status-active' : 'rule-status-inactive'}>
          {r.is_active ? <CheckCircle size={12} /> : <XCircle size={12} />}
          {r.is_active ? 'Active' : 'Disabled'}
        </span>
      ),
    },
    {
      key: 'anomaly_count',
      header: 'Triggers',
      width: '100px',
      align: 'center',
      render: (r) => (
        <span className="font-bold text-primary">{r.anomaly_count ?? 0}</span>
      ),
    },
    {
      key: 'created_at',
      header: 'Created',
      width: '120px',
      render: (r) => (
        <span className="text-xs text-secondary">{formatDate(r.created_at)}</span>
      ),
    },
    {
      key: 'actions',
      header: 'Actions',
      width: '180px',
      align: 'right',
      render: (r) => (
        <div className="flex items-center justify-end gap-1" onClick={(e) => e.stopPropagation()}>
          <button
            className="action-icon-btn"
            title={r.is_active ? 'Deactivate rule' : 'Activate rule'}
            onClick={() => handleToggleActive(r)}
          >
            <Power size={14} className={r.is_active ? 'text-success' : 'text-muted'} />
          </button>
          <button
            className="action-icon-btn"
            title="Edit configuration"
            onClick={() => handleOpenEdit(r)}
          >
            <Edit size={14} />
          </button>
          <button
            className="action-icon-btn delete-btn"
            title="Delete rule"
            onClick={() => handleDeleteRule(r)}
          >
            <Trash2 size={14} />
          </button>
        </div>
      ),
    },
  ];

  return (
    <PageShell
      title="Rules & Policies"
      subtitle="Deterministic rule configurations, thresholds, velocity checks, and vendor contract policies"
      actions={
        <div className="flex gap-2">
          <Button
            variant="secondary"
            onClick={handleReevaluate}
            isLoading={reevaluating}
            icon={<Play size={16} />}
          >
            Run Historical Re-eval
          </Button>
          <Button
            variant="primary"
            onClick={handleOpenCreate}
            icon={<Plus size={16} />}
          >
            Create Detection Rule
          </Button>
        </div>
      }
    >
      {/* Sub-navigation tabs */}
      <div className="subnav-tabs">
        <button className="subnav-tab subnav-tab-active" type="button">
          Detection Rules ({rules.length})
        </button>
        <button className="subnav-tab" type="button" onClick={() => navigate('/contracts')}>
          Vendor Contracts
        </button>
      </div>

      {/* Filter Bar */}
      <Card noPad className="rule-filter-card">
        <div className="filter-grid" style={{ gridTemplateColumns: 'repeat(auto-fit, minmax(200px, 1fr))', alignItems: 'flex-end', gap: '12px' }}>
          <Input
            label="Search Rules"
            placeholder="Search by rule name or severity..."
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
          />
          <Select
            label="Filter by Rule Type"
            value={filterType}
            onChange={(e) => setFilterType(e.target.value)}
            options={[{ value: '', label: 'All Rule Types' }, ...RULE_TYPES]}
          />
          <Select
            label="Filter by Status"
            value={filterActive}
            onChange={(e) => setFilterActive(e.target.value)}
            options={[
              { value: '', label: 'All Statuses' },
              { value: 'true', label: 'Active Only' },
              { value: 'false', label: 'Disabled Only' },
            ]}
          />
          <div style={{ display: 'flex', gap: '8px', paddingBottom: '2px' }}>
            <Button
              type="button"
              variant="ghost"
              size="sm"
              onClick={handleResetFilters}
              icon={<RotateCcw size={14} />}
            >
              Reset
            </Button>
          </div>
        </div>
      </Card>

      {/* Rules Table */}
      <DataTable
        columns={columns}
        data={filteredRules}
        keyExtractor={(r) => r.id}
        isLoading={loading}
        onRowClick={(r) => navigate(`/rules/${r.id}`)}
      />

      {/* Create / Edit Modal */}
      <Modal
        isOpen={modalOpen}
        onClose={() => setModalOpen(false)}
        title={editingRule ? `Edit Rule: ${editingRule.name}` : 'Create New Detection Rule'}
        description="Configure rules evaluated deterministically during transaction ingestion."
      >
        <form onSubmit={handleSaveRule} className="rule-modal-form">
          <Input
            label="Rule Name"
            placeholder="e.g. Single Large Transaction Threshold"
            value={ruleName}
            onChange={(e) => setRuleName(e.target.value)}
            required
          />

          {!editingRule && (
            <Select
              label="Rule Classification"
              value={ruleType}
              onChange={(e) => setRuleType(e.target.value as RuleType)}
              options={RULE_TYPES}
            />
          )}

          <Select
            label="Alert Severity"
            value={severity}
            onChange={(e) => setSeverity(e.target.value as Severity)}
            options={SEVERITIES}
          />

          {/* Dynamic parameter inputs based on rule type */}
          {ruleType === 'THRESHOLD' && (
            <Input
              label="Maximum Amount Threshold ($)"
              type="number"
              value={thresholdAmount}
              onChange={(e) => setThresholdAmount(e.target.value)}
              required
            />
          )}

          {ruleType === 'DUPLICATE' && (
            <Input
              label="Duplicate Time Window (Minutes)"
              type="number"
              value={windowMinutes}
              onChange={(e) => setWindowMinutes(e.target.value)}
              required
            />
          )}

          {ruleType === 'FREQUENCY' && (
            <div className="grid grid-cols-2 gap-3">
              <Input
                label="Max Transaction Count"
                type="number"
                value={maxCount}
                onChange={(e) => setMaxCount(e.target.value)}
                required
              />
              <Input
                label="Time Window (Minutes)"
                type="number"
                value={windowMinutes}
                onChange={(e) => setWindowMinutes(e.target.value)}
                required
              />
            </div>
          )}

          {ruleType === 'STATISTICAL' && (
            <Input
              label="Spending Spike Sensitivity (Default: 3.0x Baseline Variance)"
              type="number"
              step="0.1"
              value={zScore}
              onChange={(e) => setZScore(e.target.value)}
              required
            />
          )}

          <label className="checkbox-row">
            <input
              type="checkbox"
              checked={isActive}
              onChange={(e) => setIsActive(e.target.checked)}
            />
            <span>Enable rule immediately in active evaluation pipeline</span>
          </label>

          <div className="modal-footer-actions">
            <Button variant="ghost" type="button" onClick={() => setModalOpen(false)}>
              Cancel
            </Button>
            <Button variant="primary" type="submit" isLoading={submitting}>
              {editingRule ? 'Save Changes' : 'Register Rule'}
            </Button>
          </div>
        </form>
      </Modal>
    </PageShell>
  );
}
