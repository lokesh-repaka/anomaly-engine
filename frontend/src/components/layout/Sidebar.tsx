import { useState, useRef, useCallback } from 'react';
import { NavLink } from 'react-router-dom';
import {
  Home,
  LayoutDashboard,
  CreditCard,
  AlertTriangle,
  ShieldCheck,
  BrainCircuit,
  Clock,
  Settings,
  ShieldAlert,
  ChevronLeft,
  ChevronRight,
  Sparkles,
  ChevronDown,
  ChevronUp,
} from 'lucide-react';
import clsx from 'clsx';
import { AIConfigWidget } from '../ai/AIConfigWidget';
import { Modal } from '../ui/Modal';
import './Sidebar.css';

interface SidebarProps {
  collapsed: boolean;
  onToggle: () => void;
  width?: number;
  onResize?: (newWidth: number) => void;
}

interface NavItem {
  path: string;
  label: string;
  icon: React.ComponentType<{ size?: number; className?: string }>;
}

interface NavSection {
  title: string;
  items: NavItem[];
}

const NAV_SECTIONS: NavSection[] = [
  {
    title: 'Overview',
    items: [
      { path: '/', label: 'Overview & Blueprint', icon: Home },
      { path: '/dashboard', label: 'Dashboard', icon: LayoutDashboard },
      { path: '/transactions', label: 'Transactions', icon: CreditCard },
      { path: '/anomalies', label: 'Anomalies', icon: AlertTriangle },
    ],
  },
  {
    title: 'Detection',
    items: [
      { path: '/rules', label: 'Rules & Contracts', icon: ShieldCheck },
      { path: '/ml', label: 'Models', icon: BrainCircuit },
    ],
  },
  {
    title: 'System',
    items: [
      { path: '/jobs', label: 'Jobs', icon: Clock },
      { path: '/settings', label: 'Settings', icon: Settings },
    ],
  },
];

export function Sidebar({ collapsed, onToggle, width, onResize }: SidebarProps) {
  const [showAiModal, setShowAiModal] = useState(false);
  const [aiExpanded, setAiExpanded] = useState(true);
  const [isDragging, setIsDragging] = useState(false);
  const dragStartX = useRef(0);
  const dragStartWidth = useRef(0);

  const handleDragStart = useCallback(
    (e: React.MouseEvent) => {
      e.preventDefault();
      dragStartX.current = e.clientX;
      dragStartWidth.current = width ?? 240;
      setIsDragging(true);
      document.body.classList.add('sidebar-resizing');

      const onMouseMove = (ev: MouseEvent) => {
        const delta = ev.clientX - dragStartX.current;
        const newWidth = dragStartWidth.current + delta;
        onResize?.(newWidth);
      };

      const onMouseUp = () => {
        setIsDragging(false);
        document.body.classList.remove('sidebar-resizing');
        window.removeEventListener('mousemove', onMouseMove);
        window.removeEventListener('mouseup', onMouseUp);
      };

      window.addEventListener('mousemove', onMouseMove);
      window.addEventListener('mouseup', onMouseUp);
    },
    [width, onResize]
  );

  return (
    <aside
      className={clsx('sidebar', collapsed && 'sidebar-collapsed', isDragging && 'sidebar-dragging')}
      style={{ width: width ? `${width}px` : undefined }}
    >
      {/* Drag-to-resize handle */}
      <div
        className="sidebar-resize-handle"
        onMouseDown={handleDragStart}
        title="Drag to resize"
      />
      <div className="sidebar-header">
        <div className="sidebar-brand">
          <div
            className="brand-logo"
            onClick={collapsed ? onToggle : undefined}
            title={collapsed ? "Click to expand sidebar (Ctrl+B)" : undefined}
            style={{ cursor: collapsed ? 'pointer' : 'default' }}
          >
            <ShieldAlert size={22} className="brand-icon" />
          </div>
          {!collapsed && <span className="brand-title">AnomalyEngine</span>}
        </div>
        <button
          type="button"
          className="sidebar-toggle"
          onClick={onToggle}
          title={collapsed ? 'Expand sidebar (Ctrl+B)' : 'Collapse sidebar (Ctrl+B)'}
          aria-label={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
        >
          {collapsed ? <ChevronRight size={16} /> : <ChevronLeft size={16} />}
        </button>
      </div>

      <nav className="sidebar-nav">
        {NAV_SECTIONS.map((section) => (
          <div key={section.title} className="nav-section">
            {!collapsed && <div className="nav-section-title">{section.title}</div>}
            <div className="nav-section-items">
              {section.items.map((item) => {
                const Icon = item.icon;
                return (
                  <NavLink
                    key={item.path}
                    to={item.path}
                    end={item.path === '/'}
                    className={({ isActive }) =>
                      clsx(
                        'nav-link',
                        (isActive ||
                          (item.path === '/rules' &&
                            window.location.pathname.startsWith('/contracts'))) &&
                          'nav-link-active'
                      )
                    }
                    title={collapsed ? item.label : undefined}
                  >
                    <Icon size={18} className="nav-icon" />
                    {!collapsed && <span className="nav-label">{item.label}</span>}
                  </NavLink>
                );
              })}
            </div>
          </div>
        ))}
      </nav>

      {/* ── AI Provider & Key Configuration Section ── */}
      {!collapsed ? (
        <div className="sidebar-ai-container">
          <div
            className="sidebar-ai-toggle"
            onClick={() => setAiExpanded(!aiExpanded)}
            role="button"
            tabIndex={0}
          >
            <div className="flex items-center gap-2">
              <Sparkles size={14} className="text-primary-accent" />
              <span className="sidebar-ai-title">AI Engine & Model</span>
            </div>
            {aiExpanded ? <ChevronDown size={14} /> : <ChevronUp size={14} />}
          </div>
          {aiExpanded && (
            <div className="sidebar-ai-body">
              <AIConfigWidget compact />
            </div>
          )}
        </div>
      ) : (
        <div className="sidebar-ai-collapsed-wrap">
          <button
            type="button"
            className="sidebar-ai-collapsed-btn"
            onClick={() => setShowAiModal(true)}
            title="Configure AI Engine & API Keys (Groq / Gemini / Jev)"
            aria-label="Configure AI Engine"
          >
            <Sparkles size={18} />
          </button>
        </div>
      )}

      <div className="sidebar-footer">
        {!collapsed && (
          <div className="system-pill">
            <span className="status-dot-pulse" />
            <span className="system-pill-text">v0.1.0 • OSS</span>
          </div>
        )}
        <button
          type="button"
          className="sidebar-footer-toggle-btn"
          onClick={onToggle}
          title={collapsed ? 'Expand sidebar (Ctrl+B)' : 'Collapse sidebar (Ctrl+B)'}
          aria-label={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
        >
          {collapsed ? <ChevronRight size={16} /> : <ChevronLeft size={16} />}
          {!collapsed && <span className="toggle-label">Collapse</span>}
        </button>
      </div>

      {/* AI Modal when accessed via collapsed bar */}
      <Modal
        isOpen={showAiModal}
        onClose={() => setShowAiModal(false)}
        title="AI Engine & Model Selection"
        description="Configure your LLM provider, select Groq, Gemini, or Jev models, and securely set API keys."
        size="md"
      >
        <AIConfigWidget onSaved={() => setShowAiModal(false)} />
      </Modal>
    </aside>
  );
}
