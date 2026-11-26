import { type ReactNode } from 'react';
import clsx from 'clsx';
import './PageShell.css';

interface PageShellProps {
  title: string;
  subtitle?: string;
  actions?: ReactNode;
  children: ReactNode;
  className?: string;
}

export function PageShell({
  title,
  subtitle,
  actions,
  children,
  className,
}: PageShellProps) {
  return (
    <div className={clsx('page-shell', className)}>
      <div className="page-shell-header">
        <div>
          <h1 className="page-shell-title">{title}</h1>
          {subtitle && <p className="page-shell-subtitle">{subtitle}</p>}
        </div>
        {actions && <div className="page-shell-actions">{actions}</div>}
      </div>
      <div className="page-shell-content">{children}</div>
    </div>
  );
}
