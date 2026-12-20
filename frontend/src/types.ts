export interface User {
  id: string;
  full_name: string;
  email: string;
  role: "USER" | "ADMIN";
  is_active: boolean;
  created_at: string;
  updated_at: string;
}
export interface Session {
  access_token: string;
  token_type: string;
  expires_in: number;
  user: User;
  csrf_token: string;
}
export interface Page<T> {
  items: T[];
  total: number;
  offset: number;
  limit: number;
}
export interface Company {
  cik: string;
  ticker: string;
  name: string;
}
export interface Filing {
  id?: string;
  company_cik: string;
  accession_number: string;
  form_type: "10-K" | "10-Q";
  fiscal_year: number | null;
  filing_date: string;
  period_end: string | null;
  source_url: string;
  status?: string;
}
export interface Period {
  fiscal_year: number;
  fiscal_period: string;
  period_start: string;
  period_end: string;
}
export interface FinancialCitation {
  ticker: string;
  company_cik: string;
  accession_number: string;
  filing_date: string;
  form_type: string;
  taxonomy: string;
  xbrl_tag: string;
  period_start: string | null;
  period_end: string;
  source_url: string;
  xbrl_source_url: string;
}
export interface Fact extends FinancialCitation {
  metric: string;
  value: string;
  unit: string;
  currency: string;
  fiscal_year: number;
  fiscal_period: string;
}
export interface FactResult {
  metric: string;
  status: string;
  fact: Fact | null;
  warnings: string[];
}
export interface Ratio {
  metric: string;
  ticker: string;
  value: string | null;
  unit: string | null;
  formula: string;
  reporting_period: Period | null;
  input_facts: Record<string, Fact>;
  source_citations: FinancialCitation[];
  status: string;
  warnings: string[];
  limitations: string[];
}
export interface MetricsResponse {
  ticker: string;
  fiscal_year: number;
  fiscal_period: string;
  reporting_period: Period | null;
  metrics: FactResult[];
  limitations: string[];
}
export interface RatiosResponse {
  ticker: string;
  fiscal_year: number;
  reporting_period: Period | null;
  ratios: Ratio[];
  limitations: string[];
}
export interface TrendPoint {
  fiscal_year: number;
  reporting_period: Period | null;
  value: string | null;
  unit: string | null;
  status: string;
  fact: Fact | null;
  warnings: string[];
  year_over_year_growth: {
    value: string | null;
    unit: string;
    status: string;
    formula: string;
  } | null;
}
export interface TrendResponse {
  ticker: string;
  metric: string;
  start_year: number;
  end_year: number;
  points: TrendPoint[];
  limitations: string[];
}
export interface ComparisonValue {
  ticker: string;
  reporting_period: Period | null;
  value: string | null;
  unit: string | null;
  status: string;
  evidence: FactResult | Ratio;
}
export interface ComparisonEntry {
  metric: string;
  first: ComparisonValue;
  second: ComparisonValue;
  difference: string | null;
  unit: string | null;
  period_aligned: boolean | null;
  status: string;
  limitations: string[];
}
export interface ComparisonResponse {
  tickers: string[];
  fiscal_year: number;
  comparisons: ComparisonEntry[];
  limitations: string[];
}
export type Status =
  | "queued"
  | "running"
  | "completed"
  | "partial"
  | "insufficient_evidence"
  | "clarification_required"
  | "failed"
  | "cancelled";
export interface ResearchRequest {
  question: string;
  conversation_id?: string;
  tickers?: string[];
  fiscal_year?: number;
  start_year?: number;
  end_year?: number;
  form_type?: "10-K" | "10-Q";
  as_of?: string;
  section?: string;
  accession_number?: string;
  retrieval_mode?: "semantic" | "keyword" | "hybrid";
  metrics?: string[];
  top_k?: number;
}
export interface Job {
  research_id: string;
  conversation_id: string | null;
  status: Status;
  question: string;
  created_at: string;
  started_at: string | null;
  completed_at: string | null;
  error_code: string | null;
  execution_progress: number;
  report_available: boolean;
  saved: boolean;
}
export interface HistoryItem {
  research_id: string;
  conversation_id: string | null;
  question: string;
  status: Status;
  created_at: string;
  completed_at: string | null;
  tickers: string[];
  companies: string[];
  saved: boolean;
  report_available: boolean;
  summary: string | null;
}
export interface Conversation {
  id: string;
  user_id: string;
  title: string;
  archived: boolean;
  status: string;
  created_at: string;
  updated_at: string;
}
export interface ConversationDetail extends Conversation {
  history: Page<HistoryItem>;
}
export interface Statistics {
  model_call_count: number;
  llm_call_count: number;
  embedding_call_count: number;
  tool_call_count: number;
  retrieval_count: number;
  evidence_count: number;
  retry_count: number;
  supported_claim_count: number;
  rejected_claim_count: number;
  duration_ms: number;
}
export interface ResearchEvent {
  research_id?: string;
  sequence: number;
  event_type: string;
  agent_name: string | null;
  timestamp: string;
  message?: string | null;
  duration_ms?: number | null;
  statistics?: Statistics;
  error_code?: string | null;
  final_status?: Status | null;
}
export interface Citation {
  citation_id: string;
  ticker: string;
  fiscal_year: number;
  period_end: string;
  accession_number: string;
  filing_date: string;
  source_url: string;
  section: string | null;
  evidence_id: string | null;
  xbrl_tag: string | null;
  xbrl_source_url: string | null;
  supporting_excerpt: string | null;
}
export interface Claim {
  claim_id: string;
  text: string;
  claim_type: string;
  company_ticker: string;
  fiscal_year: number;
  citation_ids: string[];
  verification_status: string | null;
}
export interface Report {
  research_id: string;
  question: string;
  research_intent: string;
  executive_summary: string;
  companies: string[];
  reporting_periods: {
    ticker: string;
    fiscal_year: number;
    period_end: string;
    period_start: string | null;
  }[];
  key_findings: string[];
  financial_metrics: Fact[];
  financial_calculations: Ratio[];
  historical_trends: TrendPoint[];
  company_comparison: ComparisonEntry[];
  verified_claims: Claim[];
  citations: Citation[];
  verification_summary: {
    claim_id: string;
    status: string;
    reason: string;
    deterministic_checks_passed: boolean;
    qualitative_model_used: boolean;
    retryable: boolean;
  }[];
  limitations: string[];
  warnings: string[];
  status: Status;
  model_id: string | null;
  generated_at: string;
  execution_statistics: Statistics;
}
export interface Feedback {
  id: string;
  research_id: string;
  rating: number;
  comment: string | null;
  created_at: string;
  updated_at: string | null;
}
export interface IngestionJob {
  id: string;
  filing_id: string;
  status: string;
  attempts: number;
  error_code: string | null;
  created_at: string;
  completed_at: string | null;
}
export interface IndexStatus {
  collection_name: string;
  embedding_provider: string;
  embedding_model: string;
  embedding_dimension: number | null;
  total_indexed_chunks: number;
  indexed_companies: string[];
  indexed_filings: string[];
}
export interface IndexSummary {
  filing_id: string;
  total_chunks: number;
  newly_indexed_chunks: number;
  updated_chunks: number;
  skipped_chunks: number;
  failed_chunks: number;
  status: string;
  error_codes: string[];
}
