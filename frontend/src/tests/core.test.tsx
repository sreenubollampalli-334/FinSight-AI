import { describe, it, expect } from "vitest";
import { render, screen } from "@testing-library/react";
import { formatValue, safeSource } from "../utils";
import { SSEDecoder, parseFrame, nextCursor } from "../hooks/useResearchStream";
import { Timeline } from "../components/Timeline";
import { agentState } from "../components/agent-state";
import {
  FinancialMetricCard,
  ComparisonResults,
} from "../components/Financial";
import { CitationCard, ReportView } from "../components/Report";
import type {
  Citation,
  ResearchEvent,
  Report,
  ComparisonEntry,
} from "../types";

const event = (type: string, agent: string, sequence = 0): ResearchEvent => ({
  event_type: type,
  agent_name: agent,
  sequence,
  timestamp: "2026-01-01T00:00:00Z",
});
describe("Financial data", () => {
  it("formats values with actual units and avoids zero for missing values", () => {
    expect(formatValue("2500000000", "USD")).toBe("$2.5B");
    expect(formatValue("-125", "USD")).toBe("-$125");
    expect(formatValue("24.123", "%")).toBe("24.12%");
    expect(formatValue(null, "USD")).toBe("Unavailable");
    expect(formatValue("0", "USD")).toBe("$0");
  });
  it("renders unavailable financial data", () => {
    render(<FinancialMetricCard fact={null} metric="revenue" />);
    expect(screen.getByText("Unavailable")).toBeInTheDocument();
    expect(screen.queryByText("$0")).not.toBeInTheDocument();
  });
  it("renders missing comparison values and alignment warnings", () => {
    const entry: ComparisonEntry = {
      metric: "revenue",
      first: {
        ticker: "AAPL",
        reporting_period: null,
        value: "123",
        unit: "USD",
        status: "completed",
        evidence: {
          metric: "revenue",
          status: "completed",
          fact: null,
          warnings: [],
        },
      },
      second: {
        ticker: "MSFT",
        reporting_period: null,
        value: null,
        unit: "USD",
        status: "insufficient_data",
        evidence: {
          metric: "revenue",
          status: "insufficient_data",
          fact: null,
          warnings: [],
        },
      },
      difference: null,
      unit: "USD",
      status: "insufficient_data",
      period_aligned: false,
      limitations: ["Missing data"],
    };
    render(<ComparisonResults entries={[entry]} />);
    expect(screen.getAllByText("Unavailable").length).toBeGreaterThan(1);
    expect(screen.getByText("Different period ends")).toBeInTheDocument();
  });
});
describe("SSE and agent timeline", () => {
  it("incrementally parses frames, CRLF, comments and multiline data", () => {
    const parser = new SSEDecoder();
    expect(parser.push("id: 1\r\nevent: progress\r\ndata: part")).toEqual([]);
    expect(parser.push(" one\r\ndata: part two\r\n\r\n: ping\n\n")).toEqual([
      { id: "1", event: "progress", data: "part one\npart two" },
    ]);
  });
  it("replays only newer persistent event IDs", () => {
    const first = parseFrame("id: 10\nevent: node_completed\ndata: {}")!;
    expect(nextCursor(8, first)).toBe(10);
    expect(nextCursor(10, first)).toBe(10);
    expect(nextCursor(10, { event: "heartbeat", data: "{}" })).toBe(10);
  });
  it("shows actual completed, pending, skipped and failed agents", () => {
    const events = [
      event("planning_started", "supervisor"),
      event("planning_completed", "supervisor", 1),
      event("node_failed", "financial", 2),
    ];
    expect(agentState(events, "supervisor", "completed")).toBe("completed");
    expect(agentState(events, "retrieval", "completed")).toBe("skipped");
    expect(agentState(events, "retrieval", "running")).toBe("pending");
    expect(agentState(events, "financial", "failed")).toBe("failed");
    render(<Timeline events={events} status="completed" connection="closed" />);
    expect(screen.getByText("Supervisor / Planner")).toBeInTheDocument();
    expect(screen.getAllByText("Skipped").length).toBeGreaterThan(0);
  });
});
const citation: Citation = {
  citation_id: "C1",
  ticker: "AAPL",
  fiscal_year: 2026,
  period_end: "2026-09-30",
  accession_number: "0000000000-26-000001",
  filing_date: "2026-10-01",
  source_url: "https://www.sec.gov/Archives/a.htm",
  section: "Risk factors",
  evidence_id: "E1",
  xbrl_tag: null,
  xbrl_source_url: null,
  supporting_excerpt: "Reported source excerpt",
};
describe("Reports and citation security", () => {
  it("only permits official HTTPS SEC external links", () => {
    expect(safeSource("javascript:alert(1)")).toBeNull();
    expect(safeSource("https://sec.gov.example.com")).toBeNull();
    expect(safeSource(citation.source_url)).toBe(citation.source_url);
    render(<CitationCard citation={citation} />);
    expect(screen.getByRole("link", { name: "SEC filing" })).toHaveAttribute(
      "rel",
      "noopener noreferrer",
    );
    expect(screen.getByText("Reported source excerpt")).toBeInTheDocument();
  });
  it("renders partial reports, limitations and skips raw HTML", () => {
    const stats = {
      model_call_count: 0,
      llm_call_count: 0,
      embedding_call_count: 0,
      tool_call_count: 1,
      retrieval_count: 0,
      evidence_count: 0,
      retry_count: 0,
      supported_claim_count: 0,
      rejected_claim_count: 1,
      duration_ms: 100,
    };
    const data: Report = {
      research_id: "test",
      question: "Research question",
      research_intent: "financial_metric",
      executive_summary: "Evidence **limited**. <script>alert(1)</script>",
      companies: ["AAPL"],
      reporting_periods: [],
      key_findings: [],
      financial_metrics: [],
      financial_calculations: [],
      historical_trends: [],
      company_comparison: [],
      verified_claims: [],
      citations: [citation],
      verification_summary: [],
      limitations: ["Missing verified source"],
      warnings: ["Partial coverage"],
      status: "partial",
      model_id: null,
      generated_at: "2026-01-01T00:00:00Z",
      execution_statistics: stats,
    };
    const { container } = render(<ReportView report={data} />);
    expect(screen.getByText("Partial", { exact: true })).toBeInTheDocument();
    expect(screen.getByText("Missing verified source")).toBeInTheDocument();
    expect(container.querySelector("script")).toBeNull();
  });
});
