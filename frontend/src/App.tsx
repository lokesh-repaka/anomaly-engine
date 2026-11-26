import { useState, useEffect, useCallback, type ReactNode } from 'react';
import { BrowserRouter, Routes, Route, Navigate, useLocation, useNavigate } from 'react-router-dom';
import { AuthProvider, useAuth } from './context/AuthContext';
import { TenantProvider } from './context/TenantContext';
import { ToastProvider } from './context/ToastContext';
import { Sidebar } from './components/layout/Sidebar';
import { TopBar } from './components/layout/TopBar';
import { LandingPage } from './components/LandingPage/LandingPage';

// Pages
import { LoginPage } from './pages/LoginPage';
import { DashboardPage } from './pages/DashboardPage';
import { TransactionsPage } from './pages/TransactionsPage';
import { TransactionDetailPage } from './pages/TransactionDetailPage';
import { AnomaliesPage } from './pages/AnomaliesPage';
import { AnomalyDetailPage } from './pages/AnomalyDetailPage';
import { RulesPage } from './pages/RulesPage';
import { RuleDetailPage } from './pages/RuleDetailPage';
import { ContractsPage } from './pages/ContractsPage';
import { MLModelsPage } from './pages/MLModelsPage';
import { ReportsPage } from './pages/ReportsPage';
import { WebhooksPage } from './pages/WebhooksPage';
import { JobsPage } from './pages/JobsPage';
import { SettingsPage } from './pages/SettingsPage';
import { NotFoundPage } from './pages/NotFoundPage';

const SIDEBAR_MIN = 56;
const SIDEBAR_MAX = 400;
const SIDEBAR_COLLAPSED_WIDTH = 56;
const SIDEBAR_DEFAULT_WIDTH = 240;

function AppLayout({ children }: { children: ReactNode }) {
  const [sidebarCollapsed, setSidebarCollapsed] = useState<boolean>(() => {
    return localStorage.getItem('anomaly_sidebar_collapsed') === 'true';
  });
  const [sidebarWidth, setSidebarWidth] = useState<number | null>(() => {
    const saved = localStorage.getItem('anomaly_sidebar_width');
    return saved ? Number(saved) : null;
  });
  const location = useLocation();
  const navigate = useNavigate();

  const handleToggleSidebar = useCallback(() => {
    setSidebarCollapsed((prev) => {
      const next = !prev;
      localStorage.setItem('anomaly_sidebar_collapsed', String(next));
      // When expanding from collapsed, restore last saved width or default
      if (next === false && (sidebarWidth === null || sidebarWidth <= SIDEBAR_COLLAPSED_WIDTH)) {
        const restored = SIDEBAR_DEFAULT_WIDTH;
        setSidebarWidth(restored);
        localStorage.setItem('anomaly_sidebar_width', String(restored));
      }
      return next;
    });
  }, [sidebarWidth]);

  const handleSidebarResize = useCallback((newWidth: number) => {
    const clamped = Math.max(SIDEBAR_MIN, Math.min(SIDEBAR_MAX, newWidth));
    if (clamped <= SIDEBAR_COLLAPSED_WIDTH + 20) {
      // Snap to collapsed
      setSidebarCollapsed(true);
      setSidebarWidth(SIDEBAR_COLLAPSED_WIDTH);
      localStorage.setItem('anomaly_sidebar_collapsed', 'true');
      localStorage.setItem('anomaly_sidebar_width', String(SIDEBAR_COLLAPSED_WIDTH));
    } else {
      setSidebarCollapsed(false);
      setSidebarWidth(clamped);
      localStorage.setItem('anomaly_sidebar_collapsed', 'false');
      localStorage.setItem('anomaly_sidebar_width', String(clamped));
    }
  }, []);

  // If on landing or login page, render children without sidebar and topbar
  if (location.pathname === '/' || location.pathname === '/login') {
    return <>{children}</>;
  }

  // Keyboard navigation shortcuts (Cycle 5 spec) + Ctrl+B sidebar toggle
  useEffect(() => {
    let keyBuffer = '';
    let timer: ReturnType<typeof setTimeout> | undefined;

    const handleKeyDown = (e: KeyboardEvent) => {
      // Toggle sidebar on Ctrl+B or Cmd+B
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'b') {
        e.preventDefault();
        handleToggleSidebar();
        return;
      }

      // Don't trigger shortcuts when user is typing in form inputs
      if (
        ['INPUT', 'SELECT', 'TEXTAREA'].includes((e.target as HTMLElement).tagName) ||
        (e.target as HTMLElement).isContentEditable
      ) {
        return;
      }

      if (e.key === 'g') {
        keyBuffer = 'g';
        clearTimeout(timer);
        timer = setTimeout(() => {
          keyBuffer = '';
        }, 1000);
      } else if (keyBuffer === 'g') {
        if (e.key === 'd') navigate('/');
        if (e.key === 't') navigate('/transactions');
        if (e.key === 'a') navigate('/anomalies');
        if (e.key === 'r') navigate('/rules');
        keyBuffer = '';
      }
    };

    window.addEventListener('keydown', handleKeyDown);
    return () => {
      window.removeEventListener('keydown', handleKeyDown);
      clearTimeout(timer);
    };
  }, [navigate]);

  const effectiveWidth = sidebarCollapsed
    ? SIDEBAR_COLLAPSED_WIDTH
    : (sidebarWidth ?? SIDEBAR_DEFAULT_WIDTH);

  return (
    <div className="app-shell">
      <Sidebar
        collapsed={sidebarCollapsed}
        onToggle={handleToggleSidebar}
        width={effectiveWidth}
        onResize={handleSidebarResize}
      />
      <div className="app-main">
        <TopBar
          sidebarCollapsed={sidebarCollapsed}
          onToggleSidebar={handleToggleSidebar}
          onMobileMenuToggle={handleToggleSidebar}
        />
        <main className="app-content">{children}</main>
      </div>
    </div>
  );
}

export default function App() {
  return (
    <BrowserRouter>
      <AuthProvider>
        <TenantProvider>
          <ToastProvider>
            <AppLayout>
              <Routes>
                <Route path="/" element={<LandingPage />} />
                <Route path="/dashboard" element={<DashboardPage />} />
                <Route path="/login" element={<LoginPage />} />
                <Route path="/transactions" element={<TransactionsPage />} />
                <Route path="/transactions/:id" element={<TransactionDetailPage />} />
                <Route path="/anomalies" element={<AnomaliesPage />} />
                <Route path="/anomalies/:id" element={<AnomalyDetailPage />} />
                <Route path="/rules" element={<RulesPage />} />
                <Route path="/rules/:id" element={<RuleDetailPage />} />
                <Route path="/contracts" element={<ContractsPage />} />
                <Route path="/ml" element={<MLModelsPage />} />
                <Route path="/reports" element={<ReportsPage />} />
                <Route path="/webhooks" element={<WebhooksPage />} />
                <Route path="/jobs" element={<JobsPage />} />
                <Route path="/settings" element={<SettingsPage />} />
                <Route path="*" element={<NotFoundPage />} />
              </Routes>
            </AppLayout>
          </ToastProvider>
        </TenantProvider>
      </AuthProvider>
    </BrowserRouter>
  );
}
