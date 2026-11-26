import { useState, useEffect } from 'react';
import {
  Sparkles,
  Shield,
  Zap,
  Cpu,
  Eye,
  EyeOff,
  Check,
  AlertCircle,
  Loader2,
  CheckCircle2,
} from 'lucide-react';
import clsx from 'clsx';
import { aiApi } from '../../api/endpoints';
import type { AIConfigResponse } from '../../types';
import './AIConfigWidget.css';

interface AIConfigWidgetProps {
  compact?: boolean;
  onSaved?: () => void;
}

export function AIConfigWidget({ compact = false, onSaved }: AIConfigWidgetProps) {
  const [config, setConfig] = useState<AIConfigResponse | null>(null);
  const [loading, setLoading] = useState(true);

  // 1. Decision Engine toggle: Laya vs Jev
  const [decisionEngine, setDecisionEngine] = useState<'laya' | 'jev'>('laya');
  const [jevKey, setJevKey] = useState('');
  const [showJevKey, setShowJevKey] = useState(false);

  // 2. Reasoning Provider: Groq vs Gemini
  const [llmProvider, setLlmProvider] = useState<'GROQ' | 'GEMINI'>('GROQ');
  const [selectedModel, setSelectedModel] = useState('llama-3.3-70b-versatile');
  const [llmKey, setLlmKey] = useState('');
  const [showLlmKey, setShowLlmKey] = useState(false);

  const [isSaving, setIsSaving] = useState(false);
  const [feedback, setFeedback] = useState<{ type: 'success' | 'error'; message: string } | null>(null);

  useEffect(() => {
    loadConfig();
  }, []);

  const loadConfig = async () => {
    try {
      setLoading(true);
      const data = await aiApi.getConfig();
      setConfig(data);

      const engine = (data.decision_engine || 'laya').toLowerCase();
      setDecisionEngine(engine === 'jev' || engine === 'api' ? 'jev' : 'laya');

      const prov = (data.provider || 'GROQ').toUpperCase();
      if (prov === 'GEMINI') {
        setLlmProvider('GEMINI');
        setSelectedModel(data.model || 'gemini-1.5-flash');
      } else {
        setLlmProvider('GROQ');
        setSelectedModel(data.model || 'llama-3.3-70b-versatile');
      }
    } catch {
      setDecisionEngine('laya');
      setLlmProvider('GROQ');
      setSelectedModel('llama-3.3-70b-versatile');
    } finally {
      setLoading(false);
    }
  };

  const handleDecisionToggle = (engine: 'laya' | 'jev') => {
    setDecisionEngine(engine);
    setFeedback(null);
  };

  const handleLlmToggle = (prov: 'GROQ' | 'GEMINI') => {
    setLlmProvider(prov);
    if (prov === 'GROQ') {
      setSelectedModel('llama-3.3-70b-versatile');
    } else {
      setSelectedModel('gemini-1.5-flash');
    }
    setFeedback(null);
  };

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    setIsSaving(true);
    setFeedback(null);

    try {
      const res = await aiApi.updateConfig({
        decision_engine: decisionEngine,
        jev_api_key: decisionEngine === 'jev' && jevKey.trim() ? jevKey.trim() : undefined,
        provider: llmProvider,
        model: selectedModel,
        api_key: llmKey.trim() || undefined,
        enabled: true,
      });

      setConfig(res);
      setJevKey('');
      setLlmKey('');
      setFeedback({
        type: 'success',
        message: `Saved! Decision: ${decisionEngine === 'jev' ? 'Jev' : 'Laya'} • LLM: ${llmProvider}`,
      });
      if (onSaved) onSaved();
    } catch (err: unknown) {
      const errMsg = err instanceof Error ? err.message : 'Failed to update AI configuration';
      setFeedback({
        type: 'error',
        message: errMsg,
      });
    } finally {
      setIsSaving(false);
    }
  };

  const groqModels = [
    'llama-3.3-70b-versatile',
    'llama-3.1-8b-instant',
    'mixtral-8x7b-32768',
    'gemma2-9b-it',
  ];

  const geminiModels = [
    'gemini-1.5-flash',
    'gemini-1.5-pro',
    'gemini-2.0-flash',
  ];

  if (loading && !config) {
    return (
      <div className="ai-widget flex items-center justify-center p-4">
        <Loader2 size={18} className="animate-spin text-muted" />
      </div>
    );
  }

  const hasJevKey = Boolean(config?.has_jev_key);

  return (
    <form onSubmit={handleSave} className={clsx('ai-widget', compact && 'ai-widget-compact')}>
      <div className="ai-widget-header">
        <div className="ai-widget-title-wrap">
          <div className="ai-widget-icon">
            <Sparkles size={16} />
          </div>
          <span className="ai-widget-title">AI Decision & Model</span>
        </div>
        <div className="ai-status-badge ai-status-active">
          <span className="ai-dot" />
          <span>Active</span>
        </div>
      </div>

      {/* ── 1. Toggle between Laya and Jev ── */}
      <div className="ai-toggle-group">
        <span className="ai-toggle-label">Decision Engine</span>
        <div className="ai-segmented-toggle">
          <button
            type="button"
            className={clsx('ai-segmented-btn', decisionEngine === 'laya' && 'active')}
            onClick={() => handleDecisionToggle('laya')}
          >
            <Cpu size={14} />
            <span>Laya</span>
          </button>
          <button
            type="button"
            className={clsx('ai-segmented-btn', decisionEngine === 'jev' && 'active')}
            onClick={() => handleDecisionToggle('jev')}
          >
            <Shield size={14} />
            <span>Jev</span>
          </button>
        </div>
      </div>

      {/* ── If Jev is selected, prompt for Jev API Key ── */}
      {decisionEngine === 'jev' && (
        <div className="ai-form-group">
          <label className="ai-form-label">
            <span>Jev API Key</span>
          </label>
          <div className="ai-input-wrap">
            <input
              type={showJevKey ? 'text' : 'password'}
              value={jevKey}
              onChange={(e) => setJevKey(e.target.value)}
              placeholder={hasJevKey ? `Saved (${config?.masked_jev_key || '••••••••'})` : 'Enter Jev API Key (ts_...)'}
              className="ai-input"
            />
            <button
              type="button"
              className="ai-input-toggle"
              onClick={() => setShowJevKey(!showJevKey)}
              aria-label={showJevKey ? 'Hide key' : 'Show key'}
            >
              {showJevKey ? <EyeOff size={14} /> : <Eye size={14} />}
            </button>
          </div>
          {hasJevKey && (
            <div className="ai-key-hint">
              <span className="ai-key-active-badge flex items-center gap-1">
                <CheckCircle2 size={11} /> Key Configured: {config?.masked_jev_key}
              </span>
            </div>
          )}
        </div>
      )}

      {/* ── 2. Explanations & LLM Provider (Groq vs Gemini) ── */}
      <div className="ai-toggle-group">
        <span className="ai-toggle-label">Audit & Reasoning Model</span>
        <div className="ai-segmented-toggle">
          <button
            type="button"
            className={clsx('ai-segmented-btn', llmProvider === 'GROQ' && 'active')}
            onClick={() => handleLlmToggle('GROQ')}
          >
            <Zap size={14} />
            <span>Groq</span>
          </button>
          <button
            type="button"
            className={clsx('ai-segmented-btn', llmProvider === 'GEMINI' && 'active')}
            onClick={() => handleLlmToggle('GEMINI')}
          >
            <Sparkles size={14} />
            <span>Gemini</span>
          </button>
        </div>
      </div>

      {/* Model Selection */}
      <div className="ai-form-group">
        <label className="ai-form-label">
          <span>Model</span>
        </label>
        <select
          value={selectedModel}
          onChange={(e) => setSelectedModel(e.target.value)}
          className="ai-select"
        >
          {(llmProvider === 'GROQ' ? groqModels : geminiModels).map((m) => (
            <option key={m} value={m}>
              {m}
            </option>
          ))}
        </select>
      </div>

      {/* LLM API Key */}
      <div className="ai-form-group">
        <label className="ai-form-label">
          <span>{llmProvider} API Key</span>
        </label>
        <div className="ai-input-wrap">
          <input
            type={showLlmKey ? 'text' : 'password'}
            value={llmKey}
            onChange={(e) => setLlmKey(e.target.value)}
            placeholder={
              config?.has_api_key && config.provider === llmProvider
                ? `Saved (${config.masked_api_key || '••••••••'})`
                : llmProvider === 'GROQ'
                ? 'gsk_...'
                : 'AIzaSy...'
            }
            className="ai-input"
          />
          <button
            type="button"
            className="ai-input-toggle"
            onClick={() => setShowLlmKey(!showLlmKey)}
            aria-label={showLlmKey ? 'Hide key' : 'Show key'}
          >
            {showLlmKey ? <EyeOff size={14} /> : <Eye size={14} />}
          </button>
        </div>
      </div>

      {/* Feedback Alert */}
      {feedback && (
        <div className={clsx('ai-feedback', feedback.type)}>
          {feedback.type === 'success' ? <Check size={13} /> : <AlertCircle size={13} />}
          <span>{feedback.message}</span>
        </div>
      )}

      {/* Apply Button */}
      <button
        type="submit"
        disabled={isSaving}
        className="ai-save-btn"
      >
        {isSaving ? (
          <>
            <Loader2 size={13} className="animate-spin" />
            <span>Saving...</span>
          </>
        ) : (
          <>
            <Check size={13} />
            <span>Apply & Save</span>
          </>
        )}
      </button>
    </form>
  );
}
