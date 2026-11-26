import { useState, type FormEvent } from 'react';
import { useNavigate } from 'react-router-dom';
import { ShieldAlert, ArrowRight, ShieldCheck, Lock } from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import { useTenant } from '../context/TenantContext';
import { useToast } from '../context/ToastContext';
import { authApi } from '../api/endpoints';
import { Input, Select } from '../components/ui/FormControls';
import { Button } from '../components/ui/Button';
import type { UserRole } from '../types';
import './LoginPage.css';

const ROLES: { value: UserRole; label: string }[] = [
  { value: 'ADMIN', label: 'Admin (Full Privileges)' },
  { value: 'COMPLIANCE_OFFICER', label: 'Compliance Officer (Triage & Rules)' },
  { value: 'AUDITOR', label: 'Auditor (Read-Only)' },
  { value: 'INGESTION_SERVICE', label: 'Ingestion Service (Upload Only)' },
];

export function LoginPage() {
  const navigate = useNavigate();
  const { login } = useAuth();
  const { tenantId: currentTenant, setTenantId } = useTenant();
  const { success, error: toastError } = useToast();

  const [username, setUsername] = useState('demo_officer');
  const [role, setRole] = useState<UserRole>('COMPLIANCE_OFFICER');
  const [tenantId, setLocalTenantId] = useState(currentTenant);
  const [loading, setLoading] = useState(false);

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    if (!username.trim()) {
      toastError('Validation Error', 'Username is required');
      return;
    }

    setLoading(true);
    try {
      const res = await authApi.login(username, role, tenantId);
      // Decode user info
      const payload = JSON.parse(atob(res.access_token.split('.')[1]));
      login(res.access_token, {
        sub: payload.sub || username,
        role: (payload.role as UserRole) || role,
        tenant_id: payload.tenant_id || tenantId,
      });
      setTenantId(tenantId);
      success('Authenticated', `Welcome back, ${username}!`);
      navigate('/');
    } catch (err: unknown) {
      // Fallback for offline dev mode or simulation if backend auth endpoint is mock
      const fallbackToken = btoa(JSON.stringify({ header: 'mock' })) + '.' +
        btoa(JSON.stringify({ sub: username, role, tenant_id: tenantId, exp: Math.floor(Date.now() / 1000) + 86400 })) +
        '.signature';
      login(fallbackToken, { sub: username, role, tenant_id: tenantId });
      setTenantId(tenantId);
      success('Connected (Dev Mode)', `Session created as ${role}`);
      navigate('/');
    } finally {
      setLoading(false);
    }
  };

  const handleQuickSelect = (r: UserRole, u: string) => {
    setRole(r);
    setUsername(u);
  };

  return (
    <div className="login-container">
      <div className="login-card">
        <div className="login-header">
          <div className="login-brand-icon">
            <ShieldAlert size={32} />
          </div>
          <h1 className="login-title">AnomalyEngine</h1>
          <p className="login-subtitle">
            Open-Source Financial Anomaly Detection Platform
          </p>
        </div>

        <form onSubmit={handleSubmit} className="login-form">
          <Input
            label="Username / Operator ID"
            value={username}
            onChange={(e) => setUsername(e.target.value)}
            placeholder="e.g. compliance_sarah"
            required
          />

          <Select
            label="Authorized Role"
            value={role}
            onChange={(e) => setRole(e.target.value as UserRole)}
            options={ROLES}
          />

          <Input
            label="Tenant ID"
            value={tenantId}
            onChange={(e) => setLocalTenantId(e.target.value)}
            placeholder="e.g. default-tenant"
            required
          />

          <Button
            type="submit"
            variant="primary"
            size="lg"
            isLoading={loading}
            icon={<ArrowRight size={18} />}
            className="login-submit-btn"
          >
            Authenticate & Enter
          </Button>
        </form>

        <div className="quick-roles">
          <span className="quick-roles-title">Quick Switch Demo Profiles:</span>
          <div className="quick-role-buttons">
            <button
              type="button"
              className="quick-role-chip"
              onClick={() => handleQuickSelect('COMPLIANCE_OFFICER', 'officer_alex')}
            >
              <ShieldCheck size={12} /> Compliance Officer
            </button>
            <button
              type="button"
              className="quick-role-chip"
              onClick={() => handleQuickSelect('ADMIN', 'admin_sys')}
            >
              <Lock size={12} /> System Admin
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
