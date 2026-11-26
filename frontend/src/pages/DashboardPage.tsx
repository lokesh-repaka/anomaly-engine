import { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  CreditCard,
  AlertTriangle,
  Target,
  ShieldCheck,
  ArrowRight,
  TrendingUp,
} from 'lucide-react';
import { PageShell } from '../components/layout/PageShell';
import { KPICard, Card } from '../components/ui/Card';
import { Button } from '../components/ui/Button';
import { SeverityBadge, StatusBadge, DetectionMethodBadge } from '../components/ui/Badge';
import { AnomalyTrendChart } from '../components/charts/AnomalyTrendChart';
import { SeverityDonutChart } from '../components/charts/SeverityDonutChart';
import { DetectionMethodsChart } from '../components/charts/DetectionMethodsChart';
import { SkeletonCard } from '../components/ui/Skeleton';
import { transactionsApi, anomaliesApi, rulesApi, reportsApi } from '../api/endpoints';
import { formatCurrency, formatRelativeTime } from '../utils/formatters';
import type { AnomalyListItem } from '../types';
import './DashboardPage.css';

export function DashboardPage() {
  const navigate = useNavigate();
  const [loading, setLoading] = useState(true);
  const [totalTransactions, setTotalTransactions] = useState<number>(0);
  const [openAnomalies, setOpenAnomalies] = useState<number>(0);
  const [activeRules, setActiveRules] = useState<number>(0);
  const [precisionRate, setPrecisionRate] = useState<string>('0%');
  const [recentAnomalies, setRecentAnomalies] = useState<AnomalyListItem[]>([]);
  const [trendData, setTrendData] = useState<{ date: string; count: number }[]>([]);
  const [severityBreakdown, setSeverityBreakdown] = useState<
    { name: string; value: number; color: string }[]
  >([]);
  const [detectionBreakdown, setDetectionBreakdown] = useState<
    { method: string; count: number }[]
  >([]);

  useEffect(() => {
    let mounted = true;

    async function loadDashboardData() {
      setLoading(true);
      try {
        const [txRes, anomRes, openAnomRes, rulesRes, reportsRes] = await Promise.allSettled([
          transactionsApi.list({ page: '1', page_size: '1' }),
          anomaliesApi.list({ page: '1', page_size: '10' }),
          anomaliesApi.list({ status: 'OPEN', page: '1', page_size: '1' }),
          rulesApi.list({ page_size: '100' }),
          reportsApi.precision(),
        ]);

        if (!mounted) return;

        if (txRes.status === 'fulfilled') {
          const val = txRes.value as any;
          const total = val?.pagination?.total ?? val?.total ?? 0;
          setTotalTransactions(total);
        }
        if (openAnomRes.status === 'fulfilled') {
          const val = openAnomRes.value as any;
          const total = val?.pagination?.total ?? val?.total ?? 0;
          setOpenAnomalies(total);
        }
        if (rulesRes.status === 'fulfilled') {
          const val = rulesRes.value as any;
          const items = Array.isArray(val) ? val : (Array.isArray(val?.items) ? val.items : []);
          const active = items.filter((r: any) => r.is_active !== false).length;
          setActiveRules(active);
        }
        if (reportsRes.status === 'fulfilled') {
          const repVal = reportsRes.value as any;
          if (repVal?.summary?.overall_precision !== undefined) {
            setPrecisionRate(`${(repVal.summary.overall_precision * 100).toFixed(1)}%`);
          } else if (Array.isArray(repVal) && repVal.length > 0) {
            const totalTriaged = repVal.reduce((s: number, r: any) => s + ((r.confirmed || 0) + (r.dismissed || 0)), 0);
            const totalConfirmed = repVal.reduce((s: number, r: any) => s + (r.confirmed || 0), 0);
            const avg = totalTriaged > 0 ? (totalConfirmed / totalTriaged) * 100 : 0;
            setPrecisionRate(totalTriaged > 0 ? `${avg.toFixed(1)}%` : 'N/A');
          } else {
            setPrecisionRate('N/A');
          }
        }

        if (anomRes.status === 'fulfilled') {
          const val = anomRes.value as any;
          const items: AnomalyListItem[] = Array.isArray(val?.items) ? val.items : (Array.isArray(val) ? val : []);
          setRecentAnomalies(items);

          // Build severity breakdown
          const sevMap: Record<string, number> = {
            CRITICAL: 0,
            HIGH: 0,
            MEDIUM: 0,
            LOW: 0,
          };
          const detMap: Record<string, number> = {
            RULE: 0,
            STATISTICAL: 0,
            ML: 0,
            CONTRACT: 0,
            SUPERVISED_FEEDBACK: 0,
          };

          items.forEach((a) => {
            if (sevMap[a.severity] !== undefined) sevMap[a.severity]++;
            if (detMap[a.detection_method] !== undefined) detMap[a.detection_method]++;
          });

          setSeverityBreakdown([
            { name: 'Critical', value: sevMap.CRITICAL, color: '#ef4444' },
            { name: 'High', value: sevMap.HIGH, color: '#f97316' },
            { name: 'Medium', value: sevMap.MEDIUM, color: '#eab308' },
            { name: 'Low', value: sevMap.LOW, color: '#3b82f6' },
          ]);

          setDetectionBreakdown([
            { method: 'RULE', count: detMap.RULE },
            { method: 'STATISTICAL', count: detMap.STATISTICAL },
            { method: 'ML', count: detMap.ML },
            { method: 'CONTRACT', count: detMap.CONTRACT },
            { method: 'SUPERVISED', count: detMap.SUPERVISED_FEEDBACK },
          ]);

          // Build 7-day trend across the past 7 days with honest counts
          const daysMap = new Map<string, number>();
          for (let i = 6; i >= 0; i--) {
            const d = new Date();
            d.setDate(d.getDate() - i);
            const key = d.toLocaleDateString('en-US', { weekday: 'short' });
            daysMap.set(key, 0);
          }
          items.forEach((a) => {
            const d = new Date(a.detected_at);
            const key = d.toLocaleDateString('en-US', { weekday: 'short' });
            if (daysMap.has(key)) {
              daysMap.set(key, (daysMap.get(key) || 0) + 1);
            }
          });
          const trendEntries = Array.from(daysMap.entries()).map(([date, count]) => ({ date, count }));
          setTrendData(trendEntries);
        }
      } catch {
        // Handle gracefully
      } finally {
        if (mounted) setLoading(false);
      }
    }

    loadDashboardData();
    return () => {
      mounted = false;
    };
  }, []);

  return (
    <PageShell
      title="Dashboard"
      subtitle="Overview of transactions, anomalies, and detection activity"
      actions={
        <div className="flex gap-2">
          <Button
            variant="secondary"
            onClick={() => navigate('/transactions')}
            icon={<CreditCard size={16} />}
          >
            Transactions
          </Button>
          <Button
            variant="primary"
            onClick={() => navigate('/anomalies')}
            icon={<AlertTriangle size={16} />}
          >
            Triage Queue
          </Button>
        </div>
      }
    >
      {/* ── Row 1: KPI Stat Cards ── */}
      <div className="dashboard-kpi-grid">
        {loading ? (
          <>
            <SkeletonCard />
            <SkeletonCard />
            <SkeletonCard />
            <SkeletonCard />
          </>
        ) : (
          <>
            <KPICard
              label="Total Transactions"
              value={(totalTransactions ?? 0).toLocaleString()}
              change={totalTransactions > 0 ? 'Ingested' : 'No data yet'}
              trend="neutral"
              icon={<CreditCard size={20} />}
            />
            <KPICard
              label="Open Anomalies"
              value={(openAnomalies ?? 0).toLocaleString()}
              change={(openAnomalies ?? 0) > 0 ? 'Pending review' : 'None pending'}
              trend={(openAnomalies ?? 0) > 0 ? 'up' : 'neutral'}
              icon={<AlertTriangle size={20} />}
              glowColor={(openAnomalies ?? 0) > 0 ? '#ef4444' : undefined}
            />
            <KPICard
              label="Detection Precision"
              value={precisionRate}
              change="Based on triage feedback"
              trend="neutral"
              icon={<Target size={20} />}
            />
            <KPICard
              label="Active Rules"
              value={activeRules.toString()}
              change={`${activeRules} rule${activeRules !== 1 ? 's' : ''} enabled`}
              trend="neutral"
              icon={<ShieldCheck size={20} />}
            />
          </>
        )}
      </div>

      {/* ── Onboarding Quick Start (shown when empty or first start) ── */}
      {!loading && totalTransactions === 0 && (
        <Card
          title="Getting Started with AnomalyEngine"
          subtitle="Follow these steps to ingest data, configure detection rules, and begin reviewing anomalies"
          className="onboarding-card"
        >
          <div className="onboarding-steps-grid">
            <div className="onboarding-step">
              <div className="onboarding-step-num">1</div>
              <div className="onboarding-step-content">
                <h4>Ingest Transactions</h4>
                <p>Upload a CSV file or ingest transactions via the REST API endpoint (<code>POST /api/v1/transactions</code>).</p>
                <Button size="sm" variant="secondary" onClick={() => navigate('/transactions')}>
                  Go to Transactions
                </Button>
              </div>
            </div>
            <div className="onboarding-step">
              <div className="onboarding-step-num">2</div>
              <div className="onboarding-step-content">
                <h4>Configure Rules</h4>
                <p>Set threshold amounts, duplicate windows, frequency limits, and vendor contract terms.</p>
                <Button size="sm" variant="secondary" onClick={() => navigate('/rules')}>
                  Configure Rules
                </Button>
              </div>
            </div>
            <div className="onboarding-step">
              <div className="onboarding-step-num">3</div>
              <div className="onboarding-step-content">
                <h4>Triage Anomalies</h4>
                <p>Investigate flagged suspicious activities, confirm genuine issues, or dismiss false alarms.</p>
                <Button size="sm" variant="secondary" onClick={() => navigate('/anomalies')}>
                  Review Anomalies
                </Button>
              </div>
            </div>
            <div className="onboarding-step">
              <div className="onboarding-step-num">4</div>
              <div className="onboarding-step-content">
                <h4>Train Feedback Model</h4>
                <p>After triaging anomalies, calibrate the Tier 4 supervised model to learn from analyst reviews.</p>
                <Button size="sm" variant="secondary" onClick={() => navigate('/ml')}>
                  View Models
                </Button>
              </div>
            </div>
          </div>
        </Card>
      )}

      {/* ── Row 2: Anomaly Volume Timeline ── */}
      <Card
        title="Anomaly Detection Trend (7-Day)"
        subtitle="Daily aggregate count of flagged transactions across all detection methods"
        actions={
          <div className="flex items-center gap-1 text-xs text-secondary font-medium">
            <TrendingUp size={14} className="text-muted" /> Live Ingestion Pipeline
          </div>
        }
      >
        <AnomalyTrendChart data={trendData} height={280} />
      </Card>

      {/* ── Row 3: Severity Breakdown & Detection Methods ── */}
      <div className="dashboard-charts-grid">
        <Card
          title="Severity Distribution"
          subtitle="Proportion of flagged anomalies by impact tier"
        >
          <SeverityDonutChart data={severityBreakdown} height={240} />
        </Card>

        <Card
          title="Detections by Alert Type"
          subtitle="Distribution across Policy Rules, Activity Spikes, AI Patterns & Contracts"
        >
          <DetectionMethodsChart data={detectionBreakdown} height={240} />
        </Card>
      </div>

      {/* ── Row 4: Recent Anomalies ── */}
      <Card
        title="Alerts Pending Review"
        subtitle="Latest incidents requiring compliance officer review"
        actions={
          <Button
            variant="ghost"
            size="sm"
            onClick={() => navigate('/anomalies')}
            icon={<ArrowRight size={14} />}
          >
            View All in Triage
          </Button>
        }
      >
        <div className="recent-table-wrapper">
          <table className="recent-table">
            <thead>
              <tr>
                <th>Severity</th>
                <th>Account ID</th>
                <th>Amount</th>
                <th>Detection Type</th>
                <th>Status</th>
                <th>Detected</th>
                <th>Action</th>
              </tr>
            </thead>
            <tbody>
              {recentAnomalies.length === 0 ? (
                <tr>
                  <td colSpan={7} className="text-center text-muted" style={{ padding: '32px' }}>
                    No pending anomalies found in current tenant.
                  </td>
                </tr>
              ) : (
                recentAnomalies.map((a) => (
                  <tr
                    key={a.id}
                    onClick={() => navigate(`/anomalies/${a.id}`)}
                    className="cursor-pointer"
                  >
                    <td>
                      <SeverityBadge severity={a.severity} />
                    </td>
                    <td className="font-mono text-sm">{a.account_id}</td>
                    <td className="font-semibold">
                      {formatCurrency(a.transaction_amount ?? a.amount, a.currency)}
                    </td>
                    <td>
                      <DetectionMethodBadge method={a.detection_method} />
                    </td>
                    <td>
                      <StatusBadge status={a.status} />
                    </td>
                    <td className="text-xs text-secondary">
                      {formatRelativeTime(a.detected_at)}
                    </td>
                    <td>
                      <Button
                        variant="secondary"
                        size="sm"
                        onClick={(e) => {
                          e.stopPropagation();
                          navigate(`/anomalies/${a.id}`);
                        }}
                      >
                        Inspect
                      </Button>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </Card>
    </PageShell>
  );
}
