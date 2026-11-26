import { useState, useEffect, useCallback, type FormEvent, type ChangeEvent } from 'react';
import { useNavigate } from 'react-router-dom';
import { Upload, Filter, Search, RotateCcw, FileSpreadsheet, CheckCircle2, AlertCircle } from 'lucide-react';
import { PageShell } from '../components/layout/PageShell';
import { DataTable, type Column } from '../components/ui/DataTable';
import { Modal } from '../components/ui/Modal';
import { Button } from '../components/ui/Button';
import { Input, Select } from '../components/ui/FormControls';
import { Card } from '../components/ui/Card';
import { ReferenceIdBadge } from '../components/ui/Badge';
import { transactionsApi } from '../api/endpoints';
import { useToast } from '../context/ToastContext';
import { formatCurrency, formatRelativeTime } from '../utils/formatters';
import type { Transaction } from '../types';
import './TransactionsPage.css';

const CATEGORIES = [
  { value: '', label: 'All Categories' },
  { value: 'Wire', label: 'Wire Transfer' },
  { value: 'ACH', label: 'ACH Payment' },
  { value: 'Card', label: 'Card Payment' },
  { value: 'Internal', label: 'Internal Transfer' },
  { value: 'Vendor', label: 'Vendor Payout' },
  { value: 'Cloud', label: 'Cloud Infrastructure' },
  { value: 'Software', label: 'Software Procurement / Subscriptions' },
  { value: 'Consulting', label: 'Consulting & Advisory Services' },
  { value: 'Travel', label: 'Travel & Entertainment' },
  { value: 'Professional', label: 'Professional Services' },
  { value: 'Office', label: 'Office Supplies & Logistics' },
  { value: 'Payroll', label: 'Payroll' },
];

export function TransactionsPage() {
  const navigate = useNavigate();
  const { success, error: toastError } = useToast();

  const [rawTransactions, setRawTransactions] = useState<Transaction[]>([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(true);

  // Filters
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(20);
  const [accountId, setAccountId] = useState('');
  const [category, setCategory] = useState('');
  const [minAmount, setMinAmount] = useState('');
  const [maxAmount, setMaxAmount] = useState('');

  // CSV Upload Modal
  const [uploadModalOpen, setUploadModalOpen] = useState(false);
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [uploading, setUploading] = useState(false);
  const [uploadResult, setUploadResult] = useState<{
    accepted?: number;
    rejected?: number;
    anomalies?: number;
    job_id?: string;
  } | null>(null);

  const fetchTransactions = useCallback(
    async (
      overrideCat?: string,
      overrideAcc?: string,
      overrideMin?: string,
      overrideMax?: string,
      overridePage?: number
    ) => {
      setLoading(true);
      const activeCat = overrideCat !== undefined ? overrideCat : category;
      const activeAcc = overrideAcc !== undefined ? overrideAcc : accountId;
      const activeMin = overrideMin !== undefined ? overrideMin : minAmount;
      const activeMax = overrideMax !== undefined ? overrideMax : maxAmount;
      const activePage = overridePage !== undefined ? overridePage : page;

      try {
        const params: Record<string, string> = {
          page: activePage.toString(),
          page_size: pageSize.toString(),
        };
        if (activeAcc.trim()) params.account_id = activeAcc.trim();
        if (activeCat) params.category = activeCat;
        if (activeMin && !isNaN(Number(activeMin))) params.min_amount = activeMin;
        if (activeMax && !isNaN(Number(activeMax))) params.max_amount = activeMax;

        const res = await transactionsApi.list(params);
        setRawTransactions(res.items);
        setTotal(res.total);
      } catch {
        setRawTransactions([]);
        setTotal(0);
      } finally {
        setLoading(false);
      }
    },
    [page, pageSize, category, accountId, minAmount, maxAmount]
  );

  // Auto-fetch whenever page, category, minAmount, maxAmount change
  useEffect(() => {
    fetchTransactions();
  }, [page, pageSize, category, minAmount, maxAmount]);

  // Client-side filtering ensures instant, bulletproof matching
  const filteredTransactions = rawTransactions.filter((tx) => {
    if (category) {
      const selectedNorm = category.toLowerCase().replace(/[_\s-]/g, '');
      const txNorm = (tx.category || '').toLowerCase().replace(/[_\s-]/g, '');
      if (!txNorm.includes(selectedNorm) && !selectedNorm.includes(txNorm)) {
        return false;
      }
    }
    if (accountId.trim()) {
      const q = accountId.toLowerCase().trim();
      const matchAcc = (tx.account_id || '').toLowerCase().includes(q);
      const matchRef = (tx.transaction_ref || tx.id || '').toLowerCase().includes(q);
      const matchMerchant = ((tx as any).merchant_name || '').toLowerCase().includes(q);
      if (!matchAcc && !matchRef && !matchMerchant) return false;
    }
    if (minAmount && !isNaN(Number(minAmount)) && Number(minAmount) > 0) {
      if (Number(tx.amount) < Number(minAmount)) return false;
    }
    if (maxAmount && !isNaN(Number(maxAmount)) && Number(maxAmount) > 0) {
      if (Number(tx.amount) > Number(maxAmount)) return false;
    }
    return true;
  });

  const handleFilterSubmit = (e: FormEvent) => {
    e.preventDefault();
    setPage(1);
    fetchTransactions(category, accountId, minAmount, maxAmount, 1);
  };

  const handleResetFilters = () => {
    setAccountId('');
    setCategory('');
    setMinAmount('');
    setMaxAmount('');
    setPage(1);
    fetchTransactions('', '', '', '', 1);
  };

  const handleFileChange = (e: ChangeEvent<HTMLInputElement>) => {
    if (e.target.files && e.target.files[0]) {
      setSelectedFile(e.target.files[0]);
      setUploadResult(null);
    }
  };

  const handleUpload = async () => {
    if (!selectedFile) {
      toastError('Error', 'Please select a CSV file to upload.');
      return;
    }

    setUploading(true);
    try {
      // Automatically route large datasets (> 500 KB) to background async processing
      const isLargeFile = selectedFile.size > 500 * 1024;
      if (isLargeFile) {
        const res = await transactionsApi.uploadCsvAsync(selectedFile);
        setUploadResult({ job_id: res.job_id });
        success('Background Job Created', `Dataset queued for asynchronous processing. Job ID: ${res.job_id}`);
      } else {
        const res = (await transactionsApi.uploadCsv(selectedFile)) as any;
        const accepted = res.successful_inserts ?? res.accepted ?? res.total_rows_processed ?? 0;
        const rejected = (res.failed_rows ?? 0) + (res.skipped_duplicates ?? 0);
        const anomalies = res.anomalies_detected ?? 0;
        setUploadResult({ accepted, rejected, anomalies });
        success('Upload Completed', `${accepted} transaction${accepted === 1 ? '' : 's'} ingested successfully.`);
        fetchTransactions();
      }
    } catch (err: unknown) {
      toastError('Upload Failed', (err as Error).message || 'Failed to process CSV file.');
    } finally {
      setUploading(false);
    }
  };

  const columns: Column<Transaction>[] = [
    {
      key: 'id',
      header: 'Reference ID',
      width: '140px',
      render: (t) => (
        <ReferenceIdBadge
          id={t.transaction_ref || t.id}
          fullId={t.id}
        />
      ),
    },
    {
      key: 'account_id',
      header: 'Account ID',
      width: '130px',
      render: (t) => <span className="font-mono font-medium">{t.account_id}</span>,
    },
    {
      key: 'amount',
      header: 'Amount',
      width: '130px',
      align: 'right',
      render: (t) => (
        <span className="font-mono font-semibold" style={{ color: 'var(--text-primary)' }}>
          {formatCurrency(t.amount, t.currency)}
        </span>
      ),
    },
    {
      key: 'category',
      header: 'Category',
      width: '160px',
      render: (t) => (
        <span
          style={{
            display: 'inline-block',
            padding: '2px 8px',
            borderRadius: '4px',
            fontSize: '11px',
            fontWeight: 600,
            background: 'rgba(99, 102, 241, 0.1)',
            color: '#818cf8',
            border: '1px solid rgba(99, 102, 241, 0.25)',
          }}
        >
          {t.category ? t.category.replace(/_/g, ' ') : 'General Transfer'}
        </span>
      ),
    },
    {
      key: 'status',
      header: 'Ledger Status',
      width: '110px',
      render: (t) => (
        <span className="status-pill status-pill-active" style={{ fontSize: '11px' }}>
          <span className="dot-active" />
          {t.status || 'POSTED'}
        </span>
      ),
    },
    {
      key: 'occurred_at',
      header: 'Execution Time',
      width: '140px',
      render: (t) => (
        <span className="text-xs text-secondary">
          {formatRelativeTime(t.occurred_at || t.timestamp)}
        </span>
      ),
    },
    {
      key: 'anomalies',
      header: 'Risk Flags',
      width: '110px',
      align: 'center',
      render: (t) => {
        const cnt = t.anomaly_count || 0;
        if (cnt === 0) {
          return (
            <span className="flex items-center justify-center text-success" title="No violations detected">
              <CheckCircle2 size={16} />
            </span>
          );
        }
        return (
          <span className="anomaly-counter-badge" title={`${cnt} active anomaly alert(s)`}>
            <AlertCircle size={14} />
            {cnt}
          </span>
        );
      },
    },
  ];

  return (
    <PageShell
      title="Transactions"
      subtitle="Search, filter, and inspect ingested transactions and detection flags"
      actions={
        <Button
          variant="primary"
          onClick={() => {
            setSelectedFile(null);
            setUploadResult(null);
            setUploadModalOpen(true);
          }}
          icon={<Upload size={16} />}
        >
          Upload CSV
        </Button>
      }
    >
      {/* ── Filter Bar ── */}
      <Card noPad className="filter-card">
        <form onSubmit={handleFilterSubmit} className="tx-filter-form">
          <div className="filter-grid">
            <Input
              label="Account ID or Ref"
              placeholder="e.g. ACC-8921 or TX-..."
              value={accountId}
              onChange={(e) => {
                setAccountId(e.target.value);
                setPage(1);
              }}
            />
            <Select
              label="Payment Category"
              value={category}
              onChange={(e) => {
                setCategory(e.target.value);
                setPage(1);
              }}
              options={CATEGORIES}
            />
            <Input
              label="Min Amount ($)"
              type="number"
              placeholder="0.00"
              value={minAmount}
              onChange={(e) => {
                setMinAmount(e.target.value);
                setPage(1);
              }}
            />
            <Input
              label="Max Amount ($)"
              type="number"
              placeholder="100000.00"
              value={maxAmount}
              onChange={(e) => {
                setMaxAmount(e.target.value);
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
              Apply Filters
            </Button>
          </div>
        </form>
      </Card>

      {/* ── Transaction Table ── */}
      <DataTable
        columns={columns}
        data={filteredTransactions}
        keyExtractor={(t) => t.id}
        isLoading={loading}
        emptyMessage="No transactions found. Upload a CSV ledger or ingest transactions via the API."
        currentPage={page}
        totalPages={Math.ceil((filteredTransactions.length > 0 ? total : 0) / pageSize) || 1}
        totalItems={filteredTransactions.length > 0 ? total : 0}
        pageSize={pageSize}
        onPageChange={setPage}
        onPageSizeChange={(s) => {
          setPageSize(s);
          setPage(1);
        }}
        onRowClick={(t) => navigate(`/transactions/${t.id}`)}
      />

      {/* ── CSV Upload Modal ── */}
      <Modal
        isOpen={uploadModalOpen}
        onClose={() => setUploadModalOpen(false)}
        title="Ingest Transactions via CSV"
        description="Upload a CSV containing financial transactions for anomaly scoring and feature extraction."
      >
        <div className="csv-upload-form">
          <div
            className="upload-dropzone"
            onClick={() => document.getElementById('csv-file-input')?.click()}
            style={{ cursor: 'pointer' }}
          >
            <FileSpreadsheet size={40} className="upload-icon" />
            <span className="upload-text">
              {selectedFile ? (
                <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', gap: '6px' }}>
                  <span style={{ fontWeight: 600, color: 'var(--text-primary)', fontSize: '14px' }}>
                    {selectedFile.name}
                  </span>
                  <span style={{ fontSize: '12px', color: 'var(--text-secondary)' }}>
                    {(selectedFile.size / 1024).toFixed(1)} KB &bull;{' '}
                    {selectedFile.size > 500 * 1024
                      ? '⚡ Large dataset: automatically routed to background worker'
                      : '⚡ Auto-routed for instant processing'}
                  </span>
                </div>
              ) : (
                'Choose CSV file or drag and drop here'
              )}
            </span>
            <input
              type="file"
              accept=".csv"
              onChange={handleFileChange}
              className="file-input-hidden"
              id="csv-file-input"
            />
          </div>

          {uploadResult && (
            <div className="upload-results-panel">
              {uploadResult.job_id ? (
                <div className="text-sm" style={{ display: 'flex', flexDirection: 'column', gap: '8px' }}>
                  <div>
                    ⚡ <strong>Background Ingestion Scheduled:</strong> <code>{uploadResult.job_id}</code>
                  </div>
                  <div style={{ color: 'var(--text-secondary)' }}>
                    Large dataset is being processed in the background. You can track progress in the Jobs queue.
                  </div>
                  <div>
                    <Button
                      variant="secondary"
                      size="sm"
                      onClick={() => {
                        setUploadModalOpen(false);
                        navigate('/jobs');
                      }}
                    >
                      View Ingestion Jobs
                    </Button>
                  </div>
                </div>
              ) : (
                <div className="text-sm">
                  Processed: <strong className="text-success">{uploadResult.accepted} accepted</strong>
                  {uploadResult.rejected ? `, ${uploadResult.rejected} skipped/duplicate` : ''}
                  {uploadResult.anomalies ? (
                    <span style={{ color: 'var(--color-warning)', marginLeft: '6px' }}>
                      ({uploadResult.anomalies} anomalies flagged)
                    </span>
                  ) : ''}
                </div>
              )}
            </div>
          )}

          <div className="modal-footer-actions">
            <Button variant="ghost" onClick={() => setUploadModalOpen(false)}>
              Close
            </Button>
            <Button
              variant="primary"
              onClick={handleUpload}
              isLoading={uploading}
              disabled={!selectedFile}
            >
              Start Ingestion
            </Button>
          </div>
        </div>
      </Modal>
    </PageShell>
  );
}
