/* ── Types matching backend Pydantic schemas ── */

export interface PaginatedResponse<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
  has_next: boolean;
}

export interface PaginationMeta {
  total: number;
  page: number;
  page_size: number;
  has_next: boolean;
}

/* ── Transactions ── */
export interface Transaction {
  id: string;
  transaction_ref?: string;
  account_id: string;
  amount: number;
  currency?: string;
  category?: string;
  description?: string | null;
  vendor_name?: string | null;
  merchant_name?: string | null;
  unit_price?: number | null;
  quantity?: number | null;
  discount_pct?: number | null;
  occurred_at?: string;
  created_at?: string;
  timestamp?: string;
  tenant_id?: string;
  status?: string;
  anomaly_count?: number;
  features?: Record<string, unknown>;
  metadata?: Record<string, unknown>;
}

export interface TransactionCreateRequest {
  transaction_ref: string;
  account_id: string;
  amount: number;
  currency: string;
  category: string;
  description?: string;
  vendor_name?: string;
  merchant_name?: string;
  occurred_at?: string;
}

/* ── Rules ── */
export type RuleType = 'THRESHOLD' | 'DUPLICATE' | 'FREQUENCY' | 'STATISTICAL' | 'CONTRACT';
export type Severity = 'LOW' | 'MEDIUM' | 'HIGH' | 'CRITICAL';

export interface Rule {
  id: string;
  name: string;
  description?: string | null;
  rule_type: RuleType;
  severity: Severity;
  parameters?: Record<string, unknown>;
  is_active: boolean;
  anomaly_count?: number;
  created_at: string;
  updated_at?: string;
  tenant_id?: string;
}

export interface RuleCreateRequest {
  name: string;
  rule_type: RuleType;
  severity: Severity;
  parameters?: Record<string, unknown>;
  is_active?: boolean;
}

export interface RuleStats {
  rule_id: string;
  rule_name?: string;
  total_triggered: number;
  confirmed?: number;
  confirmed_count?: number;
  dismissed?: number;
  dismissed_count?: number;
  open?: number;
  open_count?: number;
  precision?: number;
  precision_rate?: number;
  last_triggered?: string;
}

/* ── Anomalies ── */
export type AnomalyStatus = 'OPEN' | 'CONFIRMED' | 'DISMISSED';
export type DetectionMethod =
  | 'RULE'
  | 'STATISTICAL'
  | 'ML'
  | 'CONTRACT'
  | 'SUPERVISED_FEEDBACK'
  | 'GBM'
  | 'VAE'
  | 'GRAPH'
  | 'TCN'
  | 'JEV';

export interface AnomalyListItem {
  id: string;
  transaction_id: string;
  account_id: string;
  severity: Severity;
  status: AnomalyStatus;
  detection_method: DetectionMethod;
  rule_id?: string | null;
  rule_name?: string | null;
  amount?: number;
  transaction_amount?: number | null;
  currency?: string;
  detected_at: string;
  tenant_id?: string;
}

export interface AnomalyFeedbackItem {
  id?: string;
  status?: string;
  decision: string;
  reviewer: string;
  notes?: string | null;
  timestamp?: string;
  created_at?: string;
}

export interface AnomalyDetail {
  id: string;
  transaction_id: string;
  rule_id?: string | null;
  rule_name?: string | null;
  account_id: string;
  amount?: number;
  currency?: string;
  severity: Severity;
  detection_method: DetectionMethod;
  status: AnomalyStatus;
  details?: Record<string, unknown>;
  detected_at: string;
  updated_at?: string;
  transaction?: Transaction | null;
  rule?: Rule | null;
  feedback?: AnomalyFeedbackItem[];
  feedback_history?: AnomalyFeedbackItem[];
  explanation?: string | ExplanationResponse | null;
  tenant_id?: string;
}

export interface TriageRequest {
  status?: AnomalyStatus;
  decision?: 'CONFIRMED' | 'DISMISSED';
  reviewer: string;
  notes?: string;
}

/* ── Explanations ── */
export interface ExplanationResponse {
  anomaly_id?: string;
  explanation?: string;
  explanation_text?: string;
  pattern_hash?: string;
  generated_at?: string;
  was_cached?: boolean;
}

/* ── Contracts ── */
export type ClauseType = 'MAX_AMOUNT' | 'MAX_UNIT_PRICE' | 'DISCOUNT_RATE' | 'MAX_QUANTITY';

export interface ContractClause {
  id?: string;
  clause_type: ClauseType | string;
  parameter_name?: string;
  parameter_value: number;
}

export interface Contract {
  id: string;
  vendor_name: string;
  account_id: string;
  effective_from: string;
  effective_to: string;
  is_active?: boolean;
  clauses?: ContractClause[];
  created_at?: string;
  tenant_id?: string;
}

export interface ContractCreateRequest {
  vendor_name: string;
  account_id: string;
  effective_from: string;
  effective_to: string;
  clauses?: ContractClause[];
}

/* ── Webhooks ── */
export interface Webhook {
  id: string;
  url: string;
  min_severity: Severity;
  events?: string[];
  secret?: string | null;
  is_active: boolean;
  created_at: string;
  tenant_id?: string;
}

export interface WebhookCreateRequest {
  url: string;
  min_severity: Severity;
  events?: string[];
  secret?: string;
}

/* ── Jobs ── */
export type JobStatus = 'PENDING' | 'PROCESSING' | 'COMPLETED' | 'FAILED';
export type JobType = 'CSV_UPLOAD' | 'HISTORICAL_REEVALUATION' | string;

export interface Job {
  id: string;
  tenant_id?: string;
  job_type: JobType;
  status: JobStatus;
  progress_pct: number;
  result_summary?: Record<string, unknown>;
  created_at?: string;
  started_at?: string | null;
  completed_at?: string | null;
}

/* ── ML Models ── */
export interface FeedbackModelInfo {
  is_trained: boolean;
  algorithm?: string | null;
  model_type?: string | null;
  model_version?: string | null;
  accuracy?: number;
  precision?: number;
  recall?: number;
  f1?: number;
  roc_auc?: number;
  sample_count?: number;
  samples_count?: number | null;
  confirmed_count?: number | null;
  dismissed_count?: number | null;
  feature_names?: string[];
  feature_columns?: string[] | null;
  evaluation_metrics?: Record<string, number> | null;
  metrics?: Record<string, number> | null;
  trained_at?: string | null;
  last_trained_at?: string | null;
  model_path?: string | null;
}

/* ── Auth ── */
export type UserRole = 'ADMIN' | 'COMPLIANCE_OFFICER' | 'AUDITOR' | 'INGESTION_SERVICE';

export interface TokenResponse {
  access_token: string;
  token_type: string;
}

export interface UserInfo {
  sub: string;
  role: UserRole;
  tenant_id: string;
  exp: number;
}

/* ── Reports ── */
export interface PrecisionReportItem {
  rule_id?: string;
  rule_name: string;
  rule_type: RuleType;
  total_triggered: number;
  confirmed: number;
  dismissed: number;
  open: number;
  precision: number;
}

/* ── Health ── */
export interface HealthResponse {
  status: string;
  database?: string;
  timestamp?: string;
  version?: string;
  uptime_seconds?: number;
  environment?: string;
}

/* ── AI Engine Configuration ── */
export interface AIProviderOption {
  id: 'GROQ' | 'GEMINI' | 'JEV' | string;
  name: string;
  description: string;
  models: string[];
  default_model: string;
  key_hint: string;
}

export interface AIConfigResponse {
  provider: string;
  model: string;
  decision_engine?: 'laya' | 'jev' | 'api' | string;
  has_api_key: boolean;
  masked_api_key: string | null;
  has_jev_key?: boolean;
  masked_jev_key?: string | null;
  jev_enabled: boolean;
  available_providers: AIProviderOption[];
}

export interface AIConfigUpdateRequest {
  provider?: string;
  model?: string;
  api_key?: string;
  decision_engine?: 'laya' | 'jev' | 'api' | string;
  jev_api_key?: string;
  enabled?: boolean;
}

/* ── Tier 5: Gradient Boosted Trees (GBM) ── */
export interface GBMFeatureImportanceItem {
  feature: string;
  importance: number;
  rank: number;
}

export interface GBMModelInfo {
  model_version: string;
  is_trained: boolean;
  model_type: string | null;
  samples_count: number | null;
  confirmed_count: number | null;
  dismissed_count: number | null;
  cv_metrics: Record<string, number> | null;
  metrics: Record<string, number> | null;
  feature_names: string[];
  feature_importances: Record<string, number> | null;
  last_trained_at: string | null;
}

/* ── Tier 6: Variational Autoencoder (VAE) ── */
export interface VAELatentPoint {
  account_id: string;
  transaction_id: string;
  x: number;
  y: number;
  reconstruction_error: number;
  is_anomaly: boolean;
}

export interface VAELatentSpaceResponse {
  points: VAELatentPoint[];
  threshold_p95: number;
  threshold_p99: number;
}

export interface VAEModelInfo {
  model_version: string;
  is_trained: boolean;
  samples_count: number | null;
  latent_dim: number | null;
  thresholds: Record<string, number> | null;
  final_loss: number | null;
  last_trained_at: string | null;
}

/* ── Tier 7: Graph Neural Network (GraphSAGE) ── */
export interface GraphTopologyStats {
  account_nodes: number;
  merchant_nodes: number;
  total_nodes: number;
  total_edges: number;
  avg_degree: number;
  circular_loops_detected: number;
  high_degree_hubs: Array<Record<string, string | number>>;
}

export interface GraphModelInfo {
  model_version: string;
  is_trained: boolean;
  nodes_count: number | null;
  edges_count: number | null;
  account_coverage: number | null;
  last_trained_at: string | null;
  topology_summary: Record<string, number> | null;
}

/* ── Tier 8: Time-Series TCN ── */
export interface TCNModelInfo {
  model_version: string;
  is_trained: boolean;
  seq_len: number | null;
  accounts_trained: number | null;
  sequences_count: number | null;
  metrics: Record<string, number> | null;
  last_trained_at: string | null;
}


