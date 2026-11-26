import type { ReactNode } from 'react';
import clsx from 'clsx';
import './Card.css';

interface CardProps {
  title?: ReactNode;
  subtitle?: ReactNode;
  actions?: ReactNode;
  glass?: boolean;
  noPad?: boolean;
  className?: string;
  children: ReactNode;
}

export function Card({ title, subtitle, actions, glass, noPad, className, children }: CardProps) {
  return (
    <div className={clsx('card', glass && 'card-glass', noPad && 'card-no-pad', className)}>
      {(title || actions) && (
        <div className="card-header">
          <div>
            {title && <h3 className="card-title">{title}</h3>}
            {subtitle && <p className="card-subtitle">{subtitle}</p>}
          </div>
          {actions && <div className="card-actions">{actions}</div>}
        </div>
      )}
      <div className={clsx('card-body', noPad && 'card-body-no-pad')}>{children}</div>
    </div>
  );
}

/* ── KPI Card ── */
interface KPICardProps {
  label: string;
  value: string | number;
  change?: string;
  trend?: 'up' | 'down' | 'neutral';
  icon?: ReactNode;
  color?: string;
  glowColor?: string;
}

export function KPICard({ label, value, change, trend, icon, color, glowColor }: KPICardProps) {
  return (
    <div
      className="kpi-card"
      style={glowColor ? { boxShadow: `0 0 16px ${glowColor}33`, borderColor: glowColor } : undefined}
    >
      <div className="kpi-header">
        <span className="kpi-label">{label}</span>
        {icon && (
          <span className="kpi-icon" style={color ? { color } : undefined}>
            {icon}
          </span>
        )}
      </div>
      <div className="kpi-value" style={color ? { color } : undefined}>
        {value}
      </div>
      {change && (
        <div className={clsx('kpi-change', trend === 'up' && 'kpi-up', trend === 'down' && 'kpi-down')}>
          {trend === 'up' ? '↑' : trend === 'down' ? '↓' : ''}
          {' '}{change}
        </div>
      )}
    </div>
  );
}
