import { useState, type ReactNode, type CSSProperties, type MouseEvent } from 'react';
import clsx from 'clsx';
import { Copy, Check } from 'lucide-react';
import {
  SEVERITY_COLORS,
  STATUS_COLORS,
  DETECTION_COLORS,
  RULE_TYPE_COLORS,
  CLIENT_STATUS_LABELS,
  CLIENT_STATUS_DESCRIPTIONS,
  CLIENT_DETECTION_LABELS,
  CLIENT_DETECTION_DESCRIPTIONS,
  truncateReferenceId,
} from '../../utils/formatters';
import type { Severity, AnomalyStatus, DetectionMethod, RuleType } from '../../types';
import './Badge.css';

interface BadgeProps {
  children: ReactNode;
  color?: string;
  className?: string;
  title?: string;
}

export function Badge({ children, color, className, title }: BadgeProps) {
  return (
    <span
      className={clsx('badge', className)}
      style={color ? ({ '--badge-color': color, '--badge-bg': `${color}22` } as CSSProperties) : undefined}
      title={title}
    >
      {children}
    </span>
  );
}

export function SeverityBadge({ severity }: { severity: Severity }) {
  return (
    <Badge color={SEVERITY_COLORS[severity]} className="badge-with-dot" title={`Severity Tier: ${severity}`}>
      <span className="badge-dot" />
      {severity}
    </Badge>
  );
}

export function StatusBadge({ status }: { status: AnomalyStatus }) {
  const label = CLIENT_STATUS_LABELS[status] || status;
  const description = CLIENT_STATUS_DESCRIPTIONS[status] || status;
  return (
    <Badge color={STATUS_COLORS[status]} title={description}>
      {label}
    </Badge>
  );
}

export function DetectionBadge({ method }: { method: DetectionMethod }) {
  const label = CLIENT_DETECTION_LABELS[method] || method;
  const description = CLIENT_DETECTION_DESCRIPTIONS[method] || method;
  return (
    <Badge color={DETECTION_COLORS[method]} title={description}>
      {label}
    </Badge>
  );
}

export const DetectionMethodBadge = DetectionBadge;

export function RuleTypeBadge({ ruleType }: { ruleType: RuleType }) {
  const labels: Record<RuleType, string> = {
    THRESHOLD: 'Amount Limit',
    DUPLICATE: 'Duplicate Check',
    FREQUENCY: 'Frequency Burst',
    STATISTICAL: 'Spending Spike',
    CONTRACT: 'Vendor Contract',
  };
  return <Badge color={RULE_TYPE_COLORS[ruleType]}>{labels[ruleType] || ruleType}</Badge>;
}

export function ReferenceIdBadge({
  id,
  fullId,
  className,
}: {
  id: string;
  fullId?: string;
  className?: string;
}) {
  const [copied, setCopied] = useState(false);
  const actualFullId = fullId || id;
  const displayFormatted = truncateReferenceId(id);

  const handleCopy = (e: MouseEvent) => {
    e.stopPropagation();
    e.preventDefault();
    navigator.clipboard.writeText(actualFullId);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  return (
    <span
      className={clsx('ref-pill', className)}
      onClick={handleCopy}
      title={`Reference ID: ${actualFullId}\n(Click to copy)`}
    >
      <span className="ref-pill-prefix">#</span>
      <span>{displayFormatted}</span>
      <button className="ref-copy-btn" type="button" aria-label="Copy reference ID">
        {copied ? <Check size={12} className="ref-copied" /> : <Copy size={11} />}
      </button>
    </span>
  );
}
