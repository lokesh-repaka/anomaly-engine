import { useEffect, useState } from 'react';
import { Download } from 'lucide-react';
import { PageShell } from '../components/layout/PageShell';
import { Card } from '../components/ui/Card';
import { Button } from '../components/ui/Button';
import { RuleTypeBadge } from '../components/ui/Badge';
import { reportsApi } from '../api/endpoints';
import { useToast } from '../context/ToastContext';
import type { PrecisionReportItem } from '../types';
import './ReportsPage.css';

export function ReportsPage() {
  const { success, error } = useToast();

  const [reports, setReports] = useState<PrecisionReportItem[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let mounted = true;
    async function loadReports() {
      setLoading(true);
      try {
        const res = (await reportsApi.precision()) as any;
        if (mounted) {
          let list: PrecisionReportItem[] = [];
          if (Array.isArray(res)) {
            list = res;
          } else if (res && (Array.isArray(res.rules) || Array.isArray(res.rule_breakdowns))) {
            const rawRules = res.rules || res.rule_breakdowns;
            list = rawRules.map((r: any) => ({
              rule_id: r.rule_id,
              rule_name: r.rule_name,
              rule_type: r.rule_type,
              total_triggered: r.total_anomalies ?? r.total_triggered ?? 0,
              confirmed: r.confirmed_count ?? r.confirmed ?? 0,
              dismissed: r.dismissed_count ?? r.dismissed ?? 0,
              open: r.pending_count ?? r.open ?? 0,
              precision: r.precision_score ?? r.precision ?? 0,
            }));
          }
          setReports(list);
        }
      } catch {
        if (mounted) {
          setReports([]);
        }
      } finally {
        if (mounted) setLoading(false);
      }
    }

    loadReports();
    return () => {
      mounted = false;
    };
  }, []);

  const handleDownload = (path: string, filename: string) => {
    try {
      const link = document.createElement('a');
      link.href = path;
      link.setAttribute('download', filename);
      document.body.appendChild(link);
      link.click();
      document.body.removeChild(link);
      success('Export Initiated', `${filename} download started.`);
    } catch {
      error('Export Failed', `Could not download ${filename}.`);
    }
  };

  return (
    <PageShell
      title="Reports & Data Export"
      subtitle="Rule detection precision metrics and CSV data exports"
    >
      {/* ── Export Action Cards ── */}
      <div className="reports-export-grid">
        <Card
          title="Rule Precision Report"
          subtitle="Precision metrics and review outcomes across all detection rules"
        >
          <Button
            variant="secondary"
            onClick={() =>
              handleDownload('/api/v1/reports/precision?format=csv', 'precision_report.csv')
            }
            icon={<Download size={16} />}
            className="w-full"
          >
            Download Precision Report (CSV)
          </Button>
        </Card>

        <Card
          title="Detected Anomalies"
          subtitle="Full record of flagged anomalies, severity ratings, and triage outcomes"
        >
          <Button
            variant="secondary"
            onClick={() =>
              handleDownload('/api/v1/anomalies/export?format=csv', 'anomalies_export.csv')
            }
            icon={<Download size={16} />}
            className="w-full"
          >
            Download Anomalies (CSV)
          </Button>
        </Card>

        <Card
          title="Transactions Ledger"
          subtitle="Export processed transaction records for external verification or audit"
        >
          <Button
            variant="secondary"
            onClick={() =>
              handleDownload('/api/v1/transactions/export?format=csv', 'transactions_export.csv')
            }
            icon={<Download size={16} />}
            className="w-full"
          >
            Download Transactions (CSV)
          </Button>
        </Card>
      </div>

      {/* ── Precision Benchmark Table ── */}
      <Card
        title="Rule Precision Metrics"
        subtitle="Calculated from reviewer triage decisions (confirmed vs dismissed anomalies)"
      >
        <div className="recent-table-wrapper">
          <table className="recent-table">
            <thead>
              <tr>
                <th>Rule Name</th>
                <th>Detection Type</th>
                <th>Total Flagged</th>
                <th>Confirmed</th>
                <th>Dismissed</th>
                <th>Pending</th>
                <th style={{ width: '220px' }}>Precision</th>
              </tr>
            </thead>
            <tbody>
              {loading ? (
                <tr>
                  <td colSpan={7} className="text-center text-muted" style={{ padding: '32px' }}>
                    Loading precision reports...
                  </td>
                </tr>
              ) : reports.length === 0 ? (
                <tr>
                  <td colSpan={7} className="text-center text-muted" style={{ padding: '32px' }}>
                    No precision data available yet. Flagged anomalies need analyst review (confirmed or dismissed) to compute precision.
                  </td>
                </tr>
              ) : (
                reports.map((r, idx) => {
                  const pct = Math.round(r.precision * 100);
                  const barColor =
                    pct >= 80 ? 'var(--accent-success)' : pct >= 50 ? 'var(--accent-warning)' : 'var(--accent-danger)';

                  return (
                    <tr key={idx}>
                      <td className="font-semibold text-primary">{r.rule_name}</td>
                      <td>
                        <RuleTypeBadge ruleType={r.rule_type} />
                      </td>
                      <td className="font-mono">{r.total_triggered}</td>
                      <td className="font-mono text-success font-semibold">{r.confirmed}</td>
                      <td className="font-mono text-muted">{r.dismissed}</td>
                      <td className="font-mono text-warning">{r.open}</td>
                      <td>
                        <div className="precision-bar-container">
                          <div className="precision-bar-track">
                            <div
                              className="precision-bar-fill"
                              style={{ width: `${pct}%`, background: barColor }}
                            />
                          </div>
                          <span className="precision-bar-label font-mono font-semibold" style={{ color: barColor }}>
                            {pct}%
                          </span>
                        </div>
                      </td>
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
