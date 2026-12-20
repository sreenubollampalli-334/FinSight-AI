import { api } from "./client";
import type {
  Company,
  Filing,
  Page,
  HistoryItem,
  Conversation,
  ConversationDetail,
  Job,
  ResearchRequest,
  ResearchEvent,
  Report,
  MetricsResponse,
  RatiosResponse,
  TrendResponse,
  ComparisonResponse,
  Feedback,
  IngestionJob,
  IndexStatus,
  IndexSummary,
} from "../types";

const get = <T>(path: string, params?: Record<string, unknown>) =>
  api.get<T>(path, { params }).then((r) => r.data);
const post = <T>(path: string, body?: unknown) =>
  api.post<T>(path, body).then((r) => r.data);
export const endpoints = {
  companies: () => get<Company[]>("/companies"),
  company: (ticker: string) =>
    get<Company>("/companies/" + encodeURIComponent(ticker)),
  filings: (ticker: string, form_type = "10-K") =>
    get<Filing[]>("/companies/" + encodeURIComponent(ticker) + "/filings", {
      form_type,
      limit: 10,
    }),
  documents: (ticker: string) =>
    get<Filing[]>("/documents", { ticker, limit: 100 }),
  metrics: (ticker: string, fiscal_year: number) =>
    get<MetricsResponse>("/financial/" + ticker + "/metrics", { fiscal_year }),
  ratios: (ticker: string, fiscal_year: number) =>
    get<RatiosResponse>("/financial/" + ticker + "/ratios", { fiscal_year }),
  trend: (
    ticker: string,
    metric: string,
    start_year: number,
    end_year: number,
  ) =>
    get<TrendResponse>("/financial/" + ticker + "/trends", {
      metric,
      start_year,
      end_year,
    }),
  compare: (tickers: string[], fiscal_year: number, metrics: string[]) =>
    post<ComparisonResponse>("/financial/compare", {
      tickers,
      fiscal_year,
      metrics,
    }),
  conversations: (offset = 0) =>
    get<Page<Conversation>>("/conversations", { offset, limit: 30 }),
  conversation: (id: string, offset = 0) =>
    get<ConversationDetail>("/conversations/" + id, { offset, limit: 20 }),
  createConversation: (title: string) =>
    post<Conversation>("/conversations", { title }),
  rename: (id: string, title: string) =>
    api
      .patch<Conversation>("/conversations/" + id, { title })
      .then((r) => r.data),
  archive: (id: string) => api.delete("/conversations/" + id),
  submit: (body: ResearchRequest) => post<Job>("/research", body),
  job: (id: string) => get<Job>("/research/" + id),
  events: (id: string) =>
    get<{ research_id: string; events: ResearchEvent[] }>(
      "/research/" + id + "/events",
    ),
  cancel: (id: string) => post<Job>("/research/" + id + "/cancel"),
  report: (id: string) => get<Report>("/reports/" + id),
  history: (params: Record<string, unknown> = {}) =>
    get<Page<HistoryItem>>("/history", params),
  saved: (offset = 0, limit = 20) =>
    get<Page<HistoryItem>>("/reports/saved", { offset, limit }),
  save: (id: string) => post<{ saved: boolean }>("/reports/" + id + "/save"),
  unsave: (id: string) => api.delete("/reports/" + id + "/save"),
  feedback: (id: string) => get<Feedback>("/research/" + id + "/feedback"),
  submitFeedback: (id: string, rating: number, comment: string) =>
    post<Feedback>("/research/" + id + "/feedback", {
      rating,
      comment: comment || null,
    }),
  ingest: (ticker: string, form_type: string, accession_number: string) =>
    post<IngestionJob>("/documents/ingest", {
      ticker,
      form_type,
      accession_number: accession_number || null,
    }),
  ingestion: (id: string) => get<IngestionJob>("/ingestion/" + id),
  indexing: () => get<IndexStatus>("/indexing/status"),
  indexFiling: (id: string) =>
    api
      .post<IndexSummary>("/indexing/filings/" + id, undefined, {
        timeout: 180000,
      })
      .then((r) => r.data),
};
