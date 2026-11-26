import { useEffect, useState } from 'react';
import { useAuth } from '../../context/AuthContext';
import { useTenant } from '../../context/TenantContext';
import { healthApi } from '../../api/endpoints';
import { LogOut, Building2, User, Activity, PanelLeftClose, PanelLeftOpen } from 'lucide-react';
import './TopBar.css';

interface TopBarProps {
  sidebarCollapsed?: boolean;
  onToggleSidebar?: () => void;
  onMobileMenuToggle?: () => void;
}

export function TopBar({ sidebarCollapsed, onToggleSidebar, onMobileMenuToggle }: TopBarProps) {
  const { user, logout, isAuthenticated } = useAuth();
  const { tenantId, setTenantId, availableTenants } = useTenant();
  const [isHealthy, setIsHealthy] = useState<boolean | null>(null);

  useEffect(() => {
    let mounted = true;
    healthApi
      .check()
      .then((res) => {
        if (mounted) setIsHealthy(res.status === 'healthy' || res.status === 'ok');
      })
      .catch(() => {
        if (mounted) setIsHealthy(false);
      });

    const interval = setInterval(() => {
      healthApi
        .check()
        .then((res) => {
          if (mounted) setIsHealthy(res.status === 'healthy' || res.status === 'ok');
        })
        .catch(() => {
          if (mounted) setIsHealthy(false);
        });
    }, 30000);

    return () => {
      mounted = false;
      clearInterval(interval);
    };
  }, []);

  return (
    <header className="topbar">
      <div className="topbar-left">
        {onToggleSidebar && (
          <button
            type="button"
            className="sidebar-toggle-btn"
            onClick={onToggleSidebar}
            title={sidebarCollapsed ? 'Expand sidebar (Ctrl+B)' : 'Collapse sidebar (Ctrl+B)'}
            aria-label={sidebarCollapsed ? 'Expand sidebar' : 'Collapse sidebar'}
          >
            {sidebarCollapsed ? <PanelLeftOpen size={18} /> : <PanelLeftClose size={18} />}
          </button>
        )}
        {onMobileMenuToggle && (
          <button
            className="mobile-menu-btn"
            onClick={onMobileMenuToggle}
            aria-label="Toggle menu"
          >
            ☰
          </button>
        )}
        <div className="tenant-selector">
          <Building2 size={16} className="tenant-icon" />
          <span className="tenant-label">Tenant:</span>
          <select
            value={tenantId}
            onChange={(e) => setTenantId(e.target.value)}
            className="tenant-select"
            aria-label="Active tenant selector"
          >
            {availableTenants.map((t) => (
              <option key={t} value={t}>
                {t}
              </option>
            ))}
          </select>
        </div>
      </div>

      <div className="topbar-right">
        <div
          className="health-status-badge"
          title={isHealthy ? 'Backend system healthy' : isHealthy === false ? 'Backend connection degraded' : 'Connecting...'}
        >
          <Activity size={14} className={isHealthy ? 'icon-healthy' : 'icon-degraded'} />
          <span className="health-text">
            {isHealthy === true ? 'ONLINE' : isHealthy === false ? 'OFFLINE' : 'CHECKING'}
          </span>
        </div>

        {isAuthenticated && user && (
          <div className="user-profile">
            <div className="user-info">
              <span className="user-name">{user.sub}</span>
              <span className="user-role-badge">{user.role}</span>
            </div>
            <button className="logout-btn" onClick={logout} title="Sign Out" aria-label="Sign out">
              <LogOut size={16} />
            </button>
          </div>
        )}
        {!isAuthenticated && (
          <a href="/login" className="login-link">
            <User size={15} />
            <span>Sign In</span>
          </a>
        )}
      </div>
    </header>
  );
}
