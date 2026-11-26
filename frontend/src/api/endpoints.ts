import { api } from './client';
import type {
  PaginatedResponse,
  AnomalyListItem,
  AnomalyDetail,
  TriageRequest,
  ExplanationResponse,
  Transaction,
  Rule,
  RuleCreateRequest,
  RuleStats,
  Contract,
  ContractCreateRequest,
  Webhook,
  WebhookCreateRequest,
  Job,
  FeedbackModelInfo,
  GBMModelInfo,
  GBMFeatureImportanceItem,
  VAEModelInfo,
  VAELatentSpaceResponse,
  GraphModelInfo,
  GraphTopologyStats,
  TCNModelInfo,
  PrecisionReportItem,
  HealthResponse,
  TokenResponse,
  AIConfigResponse,
  AIConfigUpdateRequest,
} from '../types';

/* ── Auth ── */
export const authApi = {
  login: (username: string, role: string, tenantId: string) =>
    api.post<TokenResponse>('/api/v1/auth/token', {
      username,
      role,
      tenant_id: tenantId,
    }),
  me: () => api.get<{ sub: string; role: string; tenant_id: string }>('/api/v1/auth/me'),
};

/* ── Transactions ── */
export const transactionsApi = {
  list: (params: Record<string, string>) => {
    const qs = new URLSearchParams(params).toString();
    return api.get<PaginatedResponse<Transaction>>(`/api/v1/transactions?${qs}`);
  },
  get: (id: string) => api.get<Transaction>(`/api/v1/transactions/${id}`),
  create: (data: Record<string, unknown>) =>
    api.post<Transaction>('/api/v1/transactions', data),
  uploadCsv: (file: File) => {
    const fd = new FormData();
    fd.append('file', file);
    return api.upload<Record<string, unknown>>('/api/v1/transactions/upload', fd);
  },
  uploadCsvAsync: (file: File) => {
    const fd = new FormData();
    fd.append('file', file);
    return api.upload<{ job_id: string }>('/api/v1/transactions/upload/async', fd);
  },
};

/* ── Anomalies ── */
export const anomaliesApi = {
  list: (params: Record<string, string>) => {
    const qs = new URLSearchParams(params).toString();
    return api.get<PaginatedResponse<AnomalyListItem>>(`/api/v1/anomalies?${qs}`);
  },
  get: (id: string) => api.get<AnomalyDetail>(`/api/v1/anomalies/${id}`),
  triage: (id: string, data: TriageRequest) =>
    api.post<Record<string, unknown>>(`/api/v1/anomalies/${id}/triage`, {
      decision: data.decision || data.status,
      status: data.status || data.decision,
      reviewer: data.reviewer,
      notes: data.notes,
    }),
  explain: (id: string, forceRegenerate = false) =>
    api.post<ExplanationResponse>(`/api/v1/anomalies/${id}/explain`, {
      force_regenerate: forceRegenerate,
    }),
};

/* ── Rules ── */
export const rulesApi = {
  list: (params?: Record<string, string>) => {
    const qs = params ? new URLSearchParams(params).toString() : '';
    return api.get<PaginatedResponse<Rule>>(`/api/v1/rules?${qs}`);
  },
  get: (id: string) => api.get<Rule>(`/api/v1/rules/${id}`),
  create: (data: RuleCreateRequest) => api.post<Rule>('/api/v1/rules', data),
  update: (id: string, data: Record<string, unknown>) =>
    api.patch<Rule>(`/api/v1/rules/${id}`, data),
  delete: (id: string) => api.delete<void>(`/api/v1/rules/${id}`),
  stats: (id: string) => api.get<RuleStats>(`/api/v1/rules/${id}/stats`),
};

/* ── Contracts ── */
export const contractsApi = {
  list: (params?: Record<string, string>) => {
    const qs = params ? new URLSearchParams(params).toString() : '';
    return api.get<PaginatedResponse<Contract>>(`/api/v1/contracts?${qs}`);
  },
  get: (id: string) => api.get<Contract>(`/api/v1/contracts/${id}`),
  create: (data: ContractCreateRequest) => api.post<Contract>('/api/v1/contracts', data),
  update: (id: string, data: Record<string, unknown>) =>
    api.patch<Contract>(`/api/v1/contracts/${id}`, data),
  delete: (id: string) => api.delete<void>(`/api/v1/contracts/${id}`),
};

/* ── Webhooks ── */
export const webhooksApi = {
  list: () => api.get<PaginatedResponse<Webhook>>('/api/v1/webhooks'),
  create: (data: WebhookCreateRequest) => api.post<Webhook>('/api/v1/webhooks', data),
  delete: (id: string) => api.delete<void>(`/api/v1/webhooks/${id}`),
};

/* ── Jobs ── */
export const jobsApi = {
  get: (id: string) => api.get<Job>(`/api/v1/jobs/${id}`),
};

/* ── ML (Tier 4) ── */
export const mlApi = {
  feedbackModelInfo: () => api.get<FeedbackModelInfo>('/api/v1/ml/models/feedback'),
  trainFeedback: (dryRun = false) =>
    api.post<Record<string, unknown>>('/api/v1/ml/train-feedback', { dry_run: dryRun }),
};

/* ── ML (Tier 5 - GBM) ── */
export const mlGbmApi = {
  status: () => api.get<GBMModelInfo>('/api/v1/ml/gbm/status'),
  featureImportances: () => api.get<GBMFeatureImportanceItem[]>('/api/v1/ml/gbm/feature-importances'),
  train: (modelType = 'auto', dryRun = false) =>
    api.post<Record<string, unknown>>('/api/v1/ml/gbm/train', { model_type: modelType, dry_run: dryRun }),
};

/* ── ML (Tier 6 - VAE) ── */
export const mlVaeApi = {
  status: () => api.get<VAEModelInfo>('/api/v1/ml/vae/status'),
  latentSpace: () => api.get<VAELatentSpaceResponse>('/api/v1/ml/vae/latent-space'),
  train: (epochs = 60, latentDim = 8, dryRun = false) =>
    api.post<Record<string, unknown>>('/api/v1/ml/vae/train', { epochs, latent_dim: latentDim, dry_run: dryRun }),
};

/* ── ML (Tier 7 - Graph) ── */
export const mlGraphApi = {
  status: () => api.get<GraphModelInfo>('/api/v1/ml/graph/status'),
  topology: () => api.get<GraphTopologyStats>('/api/v1/ml/graph/topology'),
  train: (lookbackDays = 7, epochs = 30, dryRun = false) =>
    api.post<Record<string, unknown>>('/api/v1/ml/graph/train', { lookback_days: lookbackDays, epochs, dry_run: dryRun }),
};

/* ── ML (Tier 8 - TCN) ── */
export const mlTcnApi = {
  status: () => api.get<TCNModelInfo>('/api/v1/ml/tcn/status'),
  train: (seqLen = 10, epochs = 35, dryRun = false) =>
    api.post<Record<string, unknown>>('/api/v1/ml/tcn/train', { seq_len: seqLen, epochs, dry_run: dryRun }),
};

/* ── Detection ── */
export const detectionApi = {
  reEvaluate: (data: Record<string, unknown>) =>
    api.post<Record<string, unknown>>('/api/v1/detection/re-evaluate', data),
  reEvaluateAsync: (data: Record<string, unknown>) =>
    api.post<{ job_id: string }>('/api/v1/detection/re-evaluate/async', data),
};

/* ── Reports ── */
export const reportsApi = {
  precision: () => api.get<PrecisionReportItem[]>('/api/v1/reports/precision'),
};

/* ── Health ── */
export const healthApi = {
  check: () => api.get<HealthResponse>('/health'),
};

/* ── AI Engine Configuration ── */
export const aiApi = {
  getConfig: () => api.get<AIConfigResponse>('/api/v1/ai/config'),
  updateConfig: (data: AIConfigUpdateRequest) =>
    api.post<AIConfigResponse>('/api/v1/ai/config', data),
};
