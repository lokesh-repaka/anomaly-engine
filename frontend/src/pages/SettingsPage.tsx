import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  ExternalLink,
  CheckCircle2,
  AlertCircle,
  Bell,
  BarChart3,
} from 'lucide-react';
import { PageShell } from '../components/layout/PageShell';
import { Card } from '../components/ui/Card';
import { useTenant } from '../context/TenantContext';
import { useAuth } from '../context/AuthContext';
import { healthApi, mlApi, aiApi } from '../api/endpoints';
import { AIConfigWidget } from '../components/ai/AIConfigWidget';
import type { HealthResponse, FeedbackModelInfo, AIConfigResponse } from '../types';
import './SettingsPage.css';

export function SettingsPage() {
  const { tenantId } = useTenant();
  const { user } = useAuth();
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [feedbackModel, setFeedbackModel] = useState<FeedbackModelInfo | null>(null);
  const [aiConfig, setAiConfig] = useState<AIConfigResponse | null>(null);
  const [isHealthLoading, setIsHealthLoading] = useState(true);

  const fetchAiConfig = () => {
    aiApi
      .getConfig()
      .then((res) => setAiConfig(res))
      .catch(() => null);
  };

  useEffect(() => {
    setIsHealthLoading(true);
    healthApi
      .check()
      .then((res) => setHealth(res))
      .catch(() => {
        setHealth({
          status: 'unreachable',
          database: 'disconnected',
          version: 'unknown',
          environment: 'offline',
        });
      })
      .finally(() => setIsHealthLoading(false));

    mlApi
      .feedbackModelInfo()
      .then((res) => setFeedbackModel(res))
      .catch(() => setFeedbackModel(null));

    fetchAiConfig();
  }, []);

  const isHealthy = health?.status === 'healthy';
  const isDbConnected = health?.database === 'connected';

  return (
    <PageShell
      title="Settings"
      subtitle="System health, active configuration, session context, and API endpoints"
      actions={
        <div style={{ display: 'flex', gap: 'var(--space-2)' }}>
          <Link to="/webhooks" className="swagger-link-btn">
            <Bell size={14} />
            <span>Webhooks</span>
          </Link>
          <Link to="/reports" className="swagger-link-btn">
            <BarChart3 size={14} />
            <span>Reports</span>
          </Link>
          <a
            href="/docs"
            target="_blank"
            rel="noreferrer"
            className="swagger-link-btn"
          >
            <ExternalLink size={14} />
            <span>OpenAPI Docs</span>
          </a>
          <a
            href="/redoc"
            target="_blank"
            rel="noreferrer"
            className="swagger-link-btn"
          >
            <ExternalLink size={14} />
            <span>ReDoc</span>
          </a>
        </div>
      }
    >
      <div className="settings-grid">
        {/* ── System Health ── */}
        <Card title="System Health" subtitle="Real-time backend service and database connectivity">
          <div className="settings-list">
            <div className="setting-item">
              <span className="setting-label">API Status</span>
              <span className="setting-value flex items-center gap-1 font-semibold">
                {isHealthLoading ? (
                  <span className="text-secondary">Checking...</span>
                ) : isHealthy ? (
                  <span className="flex items-center gap-1 text-success">
                    <CheckCircle2 size={14} /> Healthy
                  </span>
                ) : (
                  <span className="flex items-center gap-1 text-danger">
                    <AlertCircle size={14} /> {health?.status || 'Unreachable'}
                  </span>
                )}
              </span>
            </div>
            <div className="setting-item">
              <span className="setting-label">Database Connection</span>
              <span className="setting-value flex items-center gap-1 font-semibold">
                {isDbConnected ? (
                  <span className="flex items-center gap-1 text-success">
                    <CheckCircle2 size={14} /> Connected
                  </span>
                ) : (
                  <span className="flex items-center gap-1 text-danger">
                    <AlertCircle size={14} /> Disconnected
                  </span>
                )}
              </span>
            </div>
            <div className="setting-item">
              <span className="setting-label">Application Version</span>
              <span className="setting-value font-mono font-semibold text-primary">
                v{health?.version || '0.1.0'}
              </span>
            </div>
            <div className="setting-item">
              <span className="setting-label">Environment</span>
              <span className="setting-value font-mono text-secondary">
                {health?.environment || 'development'}
              </span>
            </div>
          </div>
        </Card>

        {/* ── Detection Pipeline & Tiers ── */}
        <Card title="Detection Pipeline Tiers" subtitle="Active detection modules and models in the processing pipeline">
          <div className="settings-list">
            <div className="setting-item">
              <div>
                <span className="setting-label font-medium">Tier 1: Deterministic Rules</span>
                <p className="setting-desc">Threshold, duplicate, and velocity rule checks</p>
              </div>
              <span className="feature-enabled-pill">ACTIVE</span>
            </div>
            <div className="setting-item">
              <div>
                <span className="setting-label font-medium">Tier 1b: Vendor Contracts</span>
                <p className="setting-desc">Validates price ceilings, discount limits, and allowed currencies</p>
              </div>
              <span className="feature-enabled-pill">ACTIVE</span>
            </div>
            <div className="setting-item">
              <div>
                <span className="setting-label font-medium">Tier 2: Statistical Z-Score</span>
                <p className="setting-desc">Historical deviation tracking across 7-day and 30-day windows</p>
              </div>
              <span className="feature-enabled-pill">ACTIVE</span>
            </div>
            <div className="setting-item">
              <div>
                <span className="setting-label font-medium">Tier 3: Isolation Forest ML</span>
                <p className="setting-desc">Unsupervised anomaly scoring across 10 tabular transaction features</p>
              </div>
              <span className="feature-enabled-pill">ACTIVE</span>
            </div>
            <div className="setting-item">
              <div>
                <span className="setting-label font-medium">Tier 4: Supervised Feedback</span>
                <p className="setting-desc">Logistic regression classifier trained on confirmed user reviews</p>
              </div>
              {feedbackModel?.is_trained ? (
                <span className="feature-enabled-pill">ACTIVE</span>
              ) : (
                <span className="feature-untrained-pill">UNTRAINED</span>
              )}
            </div>
            <div className="setting-item">
              <div>
                <span className="setting-label font-medium">Tier 0: AI Decision Pre-Filter & Explanations</span>
                <p className="setting-desc">
                  Active Provider: <strong>{aiConfig?.provider || 'GROQ'}</strong> • Model: <code>{aiConfig?.model || 'llama-3.3-70b-versatile'}</code>
                </p>
              </div>
              <span className={aiConfig?.has_api_key ? 'feature-enabled-pill' : 'feature-untrained-pill'}>
                {aiConfig?.has_api_key ? 'ACTIVE' : 'KEY NEEDED'}
              </span>
            </div>
          </div>
        </Card>

        {/* ── AI Engine & API Key Configuration ── */}
        <Card
          title="AI Engine & Model Selection"
          subtitle="Configure high-speed Groq, Google Gemini, or TypeSafe Jev models with runtime API keys"
        >
          <div style={{ padding: 'var(--space-2)' }}>
            <AIConfigWidget onSaved={fetchAiConfig} />
          </div>
        </Card>


        {/* ── Active Session Context ── */}
        <Card title="Active Session Context" subtitle="Current authentication and tenant workspace parameters">
          <div className="settings-list">
            <div className="setting-item">
              <span className="setting-label">Organization / Tenant ID</span>
              <span className="setting-value font-mono font-bold text-primary">{tenantId}</span>
            </div>
            <div className="setting-item">
              <span className="setting-label">Current User</span>
              <span className="setting-value font-mono font-semibold">{user?.sub || 'demo_user'}</span>
            </div>
            <div className="setting-item">
              <span className="setting-label">Assigned Role</span>
              <span className="setting-value font-mono font-semibold text-primary">
                {user?.role || 'ANALYST'}
              </span>
            </div>
            <div className="setting-item">
              <span className="setting-label">Multi-Tenancy Mode</span>
              <span className="setting-value font-mono text-secondary">
                Logical Isolation (Row-Level)
              </span>
            </div>
          </div>
        </Card>

        {/* ── API & Integration ── */}
        <Card title="API & Integration" subtitle="HTTP endpoints and connection standards for upstream ingestion">
          <div className="settings-list">
            <div className="setting-item">
              <span className="setting-label">Base API URL</span>
              <span className="setting-value font-mono text-primary">/api/v1</span>
            </div>
            <div className="setting-item">
              <span className="setting-label">Authentication Header</span>
              <span className="setting-value font-mono text-secondary">Authorization: Bearer &lt;token&gt;</span>
            </div>
            <div className="setting-item">
              <span className="setting-label">Tenant Header</span>
              <span className="setting-value font-mono text-secondary">X-Tenant-ID: &lt;tenant_id&gt;</span>
            </div>
            <div className="setting-item">
              <span className="setting-label">Rate Limiter</span>
              <span className="setting-value font-mono text-secondary">Redis Token Bucket (Tier-Based)</span>
            </div>
          </div>
        </Card>
      </div>
    </PageShell>
  );
}
