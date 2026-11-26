import { type InputHTMLAttributes, type SelectHTMLAttributes } from 'react';
import clsx from 'clsx';
import './FormControls.css';

/* ── Input ── */
interface InputProps extends InputHTMLAttributes<HTMLInputElement> {
  label?: string;
  error?: string;
  helper?: string;
}

export function Input({ label, error, helper, className, id, ...props }: InputProps) {
  const inputId = id || label?.toLowerCase().replace(/\s+/g, '-');
  return (
    <div className={clsx('form-group', error && 'form-error', className)}>
      {label && <label htmlFor={inputId} className="form-label">{label}</label>}
      <input id={inputId} className="form-input" {...props} />
      {error && <span className="form-message form-message-error">{error}</span>}
      {helper && !error && <span className="form-message">{helper}</span>}
    </div>
  );
}

/* ── Select ── */
interface SelectOption { value: string; label: string; }
interface SelectProps extends Omit<SelectHTMLAttributes<HTMLSelectElement>, 'children'> {
  label?: string;
  options: SelectOption[];
  placeholder?: string;
}

export function Select({ label, options, placeholder, className, id, ...props }: SelectProps) {
  const selectId = id || label?.toLowerCase().replace(/\s+/g, '-');
  return (
    <div className={clsx('form-group', className)}>
      {label && <label htmlFor={selectId} className="form-label">{label}</label>}
      <select id={selectId} className="form-select" {...props}>
        {placeholder && <option value="">{placeholder}</option>}
        {options.map(o => (
          <option key={o.value} value={o.value}>{o.label}</option>
        ))}
      </select>
    </div>
  );
}

/* ── Textarea ── */
interface TextareaProps extends React.TextareaHTMLAttributes<HTMLTextAreaElement> {
  label?: string;
  error?: string;
}

export function Textarea({ label, error, className, id, ...props }: TextareaProps) {
  const textareaId = id || label?.toLowerCase().replace(/\s+/g, '-');
  return (
    <div className={clsx('form-group', error && 'form-error', className)}>
      {label && <label htmlFor={textareaId} className="form-label">{label}</label>}
      <textarea id={textareaId} className="form-textarea" {...props} />
      {error && <span className="form-message form-message-error">{error}</span>}
    </div>
  );
}
