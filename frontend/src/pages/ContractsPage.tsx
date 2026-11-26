import { useState, useEffect, type FormEvent } from 'react';
import { useNavigate } from 'react-router-dom';
import { Plus, Trash2, Edit, FileText, CheckCircle2, Clock, Filter, RotateCcw } from 'lucide-react';
import { PageShell } from '../components/layout/PageShell';
import { DataTable, type Column } from '../components/ui/DataTable';
import { Modal } from '../components/ui/Modal';
import { Button } from '../components/ui/Button';
import { Input, Select } from '../components/ui/FormControls';
import { Card } from '../components/ui/Card';
import { contractsApi } from '../api/endpoints';
import { useToast } from '../context/ToastContext';
import { formatDate } from '../utils/formatters';
import type { Contract, ContractClause } from '../types';
import './ContractsPage.css';

const CLAUSE_TYPES = [
  { value: 'MAX_AMOUNT', label: 'Maximum Invoice Amount ($)' },
  { value: 'MAX_UNIT_PRICE', label: 'Max Unit Price ($)' },
  { value: 'DISCOUNT_RATE', label: 'Minimum Required Discount Rate (%)' },
  { value: 'MAX_QUANTITY', label: 'Maximum Monthly Volume / Quantity' },
];

export function ContractsPage() {
  const navigate = useNavigate();
  const { success, error: toastError } = useToast();

  const [contracts, setContracts] = useState<Contract[]>([]);
  const [loading, setLoading] = useState(true);

  // Filters
  const [search, setSearch] = useState('');
  const [filterStatus, setFilterStatus] = useState('');
  const [filterClause, setFilterClause] = useState('');

  // Modal State
  const [modalOpen, setModalOpen] = useState(false);
  const [editingContract, setEditingContract] = useState<Contract | null>(null);
  const [vendorName, setVendorName] = useState('');
  const [accountId, setAccountId] = useState('');
  const [effectiveFrom, setEffectiveFrom] = useState('');
  const [effectiveTo, setEffectiveTo] = useState('');
  const [clauses, setClauses] = useState<ContractClause[]>([
    { clause_type: 'MAX_AMOUNT', parameter_value: 50000 },
  ]);
  const [submitting, setSubmitting] = useState(false);

  const fetchContracts = async () => {
    setLoading(true);
    try {
      const params: Record<string, string> = {};
      if (search.trim()) params.search = search.trim();
      if (filterStatus === 'active') params.is_active = 'true';
      if (filterStatus === 'expired') params.is_active = 'false';

      const res = await contractsApi.list(params);
      setContracts(res.items);
    } catch {
      setContracts([]);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchContracts();
  }, [filterStatus]);

  // Client-side filtering ensures instant response
  const filteredContracts = contracts.filter((c) => {
    const isExpired = new Date(c.effective_to).getTime() < Date.now();
    if (filterStatus === 'active' && isExpired) return false;
    if (filterStatus === 'expired' && !isExpired) return false;
    if (filterClause) {
      const hasClause = c.clauses?.some((cl) => cl.clause_type === filterClause);
      if (!hasClause) return false;
    }
    if (search.trim()) {
      const q = search.toLowerCase().trim();
      const name = (c.vendor_name || (c as any).name || '').toLowerCase();
      const acc = (c.account_id || '').toLowerCase();
      const id = (c.id || '').toLowerCase();
      if (!name.includes(q) && !acc.includes(q) && !id.includes(q)) return false;
    }
    return true;
  });

  const handleResetFilters = () => {
    setSearch('');
    setFilterStatus('');
    setFilterClause('');
  };

  const handleOpenCreate = () => {
    setEditingContract(null);
    setVendorName('');
    setAccountId('');
    setEffectiveFrom(new Date().toISOString().split('T')[0]);
    setEffectiveTo(
      new Date(Date.now() + 365 * 86400000).toISOString().split('T')[0]
    );
    setClauses([{ clause_type: 'MAX_AMOUNT', parameter_value: 25000 }]);
    setModalOpen(true);
  };

  const handleOpenEdit = (contract: Contract) => {
    setEditingContract(contract);
    setVendorName(contract.vendor_name || (contract as any).name || '');
    setAccountId(contract.account_id);
    setEffectiveFrom(contract.effective_from.split('T')[0]);
    setEffectiveTo(contract.effective_to.split('T')[0]);
    setClauses(
      contract.clauses && contract.clauses.length > 0
        ? contract.clauses
        : [{ clause_type: 'MAX_AMOUNT', parameter_value: 25000 }]
    );
    setModalOpen(true);
  };

  const handleAddClause = () => {
    setClauses([...clauses, { clause_type: 'MAX_AMOUNT', parameter_value: 10000 }]);
  };

  const handleRemoveClause = (index: number) => {
    if (clauses.length <= 1) return;
    setClauses(clauses.filter((_, i) => i !== index));
  };

  const handleClauseChange = (index: number, field: string, val: unknown) => {
    const updated = [...clauses];
    updated[index] = { ...updated[index], [field]: val };
    setClauses(updated);
  };

  const handleSaveContract = async (e: FormEvent) => {
    e.preventDefault();
    if (!vendorName.trim() || !accountId.trim()) {
      toastError('Validation Error', 'Vendor name and Account ID are required.');
      return;
    }

    setSubmitting(true);
    try {
      if (editingContract) {
        await contractsApi.update(editingContract.id, {
          vendor_name: vendorName,
          account_id: accountId,
          effective_from: new Date(effectiveFrom).toISOString(),
          effective_to: new Date(effectiveTo).toISOString(),
          clauses,
        });
        success('Contract Updated', `Contract for ${vendorName} updated.`);
      } else {
        await contractsApi.create({
          vendor_name: vendorName,
          account_id: accountId,
          effective_from: new Date(effectiveFrom).toISOString(),
          effective_to: new Date(effectiveTo).toISOString(),
          clauses,
        });
        success('Contract Registered', `Contract for ${vendorName} recorded.`);
      }
      setModalOpen(false);
      fetchContracts();
    } catch (err: unknown) {
      toastError('Save Error', (err as Error).message || 'Unable to persist contract.');
    } finally {
      setSubmitting(false);
    }
  };

  const handleDeleteContract = async (contract: Contract) => {
    const vName = contract.vendor_name || (contract as any).name || 'this vendor';
    if (!window.confirm(`Delete contract for vendor "${vName}"?`)) return;
    try {
      await contractsApi.delete(contract.id);
      success('Contract Removed', `Contract for ${vName} deleted.`);
      fetchContracts();
    } catch (err: unknown) {
      toastError('Delete Error', (err as Error).message || 'Failed to delete contract.');
    }
  };

  const columns: Column<Contract>[] = [
    {
      key: 'vendor_name',
      header: 'Vendor Organization',
      width: '240px',
      render: (c) => (
        <div>
          <div className="font-semibold text-primary">{c.vendor_name || (c as any).name}</div>
          <div className="font-mono text-xs text-secondary">{c.id}</div>
        </div>
      ),
    },
    {
      key: 'account_id',
      header: 'Bound Account',
      width: '140px',
      render: (c) => <span className="font-mono text-sm">{c.account_id}</span>,
    },
    {
      key: 'effective',
      header: 'Effective Period',
      width: '200px',
      render: (c) => (
        <span className="text-xs text-secondary">
          {c.effective_from.split('T')[0]} → {c.effective_to.split('T')[0]}
        </span>
      ),
    },
    {
      key: 'clauses',
      header: 'Clauses',
      width: '140px',
      render: (c) => (
        <div style={{ display: 'flex', flexDirection: 'column', gap: '2px' }}>
          <span className="clause-count-badge">
            {c.clauses?.length || 0} Clauses
          </span>
          {c.clauses && c.clauses.length > 0 && (
            <span className="text-xs text-muted">
              {c.clauses[0].clause_type}
            </span>
          )}
        </div>
      ),
    },
    {
      key: 'status',
      header: 'Status',
      width: '120px',
      render: (c) => {
        const isExpired = new Date(c.effective_to).getTime() < Date.now();
        return isExpired ? (
          <span className="badge-expired">Expired</span>
        ) : (
          <span className="badge-active">Active</span>
        );
      },
    },
    {
      key: 'actions',
      header: 'Actions',
      width: '140px',
      align: 'right',
      render: (c) => (
        <div className="flex items-center justify-end gap-1">
          <button
            className="action-icon-btn"
            title="Edit contract"
            onClick={() => handleOpenEdit(c)}
          >
            <Edit size={14} />
          </button>
          <button
            className="action-icon-btn delete-btn"
            title="Delete contract"
            onClick={() => handleDeleteContract(c)}
          >
            <Trash2 size={14} />
          </button>
        </div>
      ),
    },
  ];

  return (
    <PageShell
      title="Vendor Contracts"
      subtitle="Tier 1b deterministic vendor limits, price ceilings, and discount policies"
      actions={
        <Button variant="primary" onClick={handleOpenCreate} icon={<Plus size={16} />} id="create-contract-btn">
          Register Contract
        </Button>
      }
    >
      {/* Sub-navigation tabs */}
      <div className="subnav-tabs">
        <button className="subnav-tab" type="button" onClick={() => navigate('/rules')}>
          Detection Rules
        </button>
        <button className="subnav-tab subnav-tab-active" type="button">
          Vendor Contracts ({contracts.length})
        </button>
      </div>

      {/* ── Filter Bar ── */}
      <Card noPad className="contract-filter-card">
        <div
          className="filter-grid"
          style={{
            gridTemplateColumns: 'repeat(auto-fit, minmax(200px, 1fr))',
            alignItems: 'flex-end',
            gap: '12px',
          }}
        >
          <Input
            label="Search Contracts"
            placeholder="Search vendor, account, or ID..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
          <Select
            label="Filter by Status"
            value={filterStatus}
            onChange={(e) => setFilterStatus(e.target.value)}
            options={[
              { value: '', label: 'All Statuses' },
              { value: 'active', label: 'Active Only' },
              { value: 'expired', label: 'Expired Only' },
            ]}
          />
          <Select
            label="Filter by Clause Type"
            value={filterClause}
            onChange={(e) => setFilterClause(e.target.value)}
            options={[{ value: '', label: 'All Clause Types' }, ...CLAUSE_TYPES]}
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

      {/* ── Table ── */}
      <DataTable
        columns={columns}
        data={filteredContracts}
        keyExtractor={(c) => c.id}
        isLoading={loading}
      />

      {/* Contract Create / Edit Modal */}
      <Modal
        isOpen={modalOpen}
        onClose={() => setModalOpen(false)}
        title={editingContract ? `Edit Contract: ${editingContract.vendor_name || (editingContract as any).name}` : 'Register Vendor Contract'}
        description="Bind an account to contract terms to trigger Tier 1 CONTRACT anomaly violations when out of bounds."
        size="lg"
      >
        <form onSubmit={handleSaveContract} className="contract-form">
          <div className="grid grid-cols-2 gap-4">
            <Input
              label="Vendor Legal Name"
              placeholder="e.g. AWS Cloud Infrastructure"
              value={vendorName}
              onChange={(e) => setVendorName(e.target.value)}
              required
            />
            <Input
              label="Bound Account ID"
              placeholder="e.g. ACC-8921"
              value={accountId}
              onChange={(e) => setAccountId(e.target.value)}
              required
            />
          </div>

          <div className="grid grid-cols-2 gap-4">
            <Input
              type="date"
              label="Effective From"
              value={effectiveFrom}
              onChange={(e) => setEffectiveFrom(e.target.value)}
              required
            />
            <Input
              type="date"
              label="Effective To"
              value={effectiveTo}
              onChange={(e) => setEffectiveTo(e.target.value)}
              required
            />
          </div>

          <div className="clauses-section">
            <div className="clauses-header">
              <span className="text-sm font-semibold">Enforced Contract Clauses ({clauses.length})</span>
              <Button type="button" variant="secondary" size="sm" onClick={handleAddClause} icon={<Plus size={14} />}>
                Add Clause
              </Button>
            </div>

            <div className="clauses-list">
              {clauses.map((clause, idx) => (
                <div key={idx} className="clause-row">
                  <Select
                    label={`Clause #${idx + 1} Type`}
                    value={clause.clause_type}
                    onChange={(e) => handleClauseChange(idx, 'clause_type', e.target.value)}
                    options={CLAUSE_TYPES}
                  />
                  <Input
                    label="Parameter Value"
                    type="number"
                    value={clause.parameter_value}
                    onChange={(e) => handleClauseChange(idx, 'parameter_value', Number(e.target.value))}
                  />
                  {clauses.length > 1 && (
                    <button
                      type="button"
                      className="action-icon-btn delete-btn"
                      style={{ marginTop: '22px' }}
                      title="Remove clause"
                      onClick={() => handleRemoveClause(idx)}
                    >
                      <Trash2 size={14} />
                    </button>
                  )}
                </div>
              ))}
            </div>
          </div>

          <div className="modal-footer-actions">
            <Button variant="ghost" onClick={() => setModalOpen(false)}>
              Cancel
            </Button>
            <Button variant="primary" type="submit" isLoading={submitting}>
              {editingContract ? 'Save Changes' : 'Register Contract'}
            </Button>
          </div>
        </form>
      </Modal>
    </PageShell>
  );
}
