import { AlertCircle, CheckCircle2, Info, X, AlertTriangle } from 'lucide-react';
import clsx from 'clsx';
import './Toast.css';

export type ToastType = 'success' | 'error' | 'warning' | 'info';

export interface ToastMessage {
  id: string;
  type: ToastType;
  title: string;
  description?: string;
}

interface ToastItemProps {
  toast: ToastMessage;
  onDismiss: (id: string) => void;
}

const ICONS = {
  success: CheckCircle2,
  error: AlertCircle,
  warning: AlertTriangle,
  info: Info,
};

export function ToastItem({ toast, onDismiss }: ToastItemProps) {
  const Icon = ICONS[toast.type];

  return (
    <div className={clsx('toast-item', `toast-${toast.type}`)} role="alert">
      <div className="toast-icon">
        <Icon size={18} />
      </div>
      <div className="toast-content">
        <div className="toast-title">{toast.title}</div>
        {toast.description && (
          <div className="toast-desc">{toast.description}</div>
        )}
      </div>
      <button
        className="toast-close"
        onClick={() => onDismiss(toast.id)}
        aria-label="Dismiss toast"
      >
        <X size={14} />
      </button>
    </div>
  );
}

export function ToastContainer({
  toasts,
  onDismiss,
}: {
  toasts: ToastMessage[];
  onDismiss: (id: string) => void;
}) {
  if (toasts.length === 0) return null;

  return (
    <div className="toast-container" aria-live="polite">
      {toasts.map((toast) => (
        <ToastItem key={toast.id} toast={toast} onDismiss={onDismiss} />
      ))}
    </div>
  );
}
