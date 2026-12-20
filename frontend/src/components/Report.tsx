import ReactMarkdown from "react-markdown";
import {
  BookOpen,
  Bookmark,
  Check,
  Clock,
  FileText,
  Printer,
  Star,
} from "lucide-react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { notify } from "../toast";
import { endpoints } from "../api/endpoints";
import type { Citation, HistoryItem, Report } from "../types";
import { dateLabel, labels, saveable } from "../utils";
import {
  Button,
  Empty,
  ErrorState,
  Loading,
  Notice,
  Panel,
  SourceLink,
  StatusBadge,
} from "./Common";
import {
  ComparisonResults,
  FinancialMetricCard,
  FinancialRatioCard,
  TrendChart,
} from "./Financial";

export function CitationCard({
  citation,
  formType,
}: {
  citation: Citation;
  formType?: string;
}) {
  return (
    <article className="source-card" id={"citation-" + citation.citation_id}>
      <header>
        <span className="citation-badge">{citation.citation_id}</span>
        <span className="muted">
          {citation.xbrl_tag ? "XBRL fact" : "Filing evidence"}
        </span>
      </header>
      <h3>
        {citation.ticker} · FY {citation.fiscal_year}
        {formType ? " · " + formType : ""}
      </h3>
      <p>
        {citation.section || citation.xbrl_tag || "SEC filing"} ·{" "}
        {dateLabel(citation.period_end)}
      </p>
      <small>
        Accession {citation.accession_number} · Filed{" "}
        {dateLabel(citation.filing_date)}
      </small>
      {citation.supporting_excerpt && (
        <blockquote>{citation.supporting_excerpt}</blockquote>
      )}
      <div className="flex gap-3 flex-wrap">
        <SourceLink url={citation.source_url} />
        {citation.xbrl_source_url && (
          <SourceLink url={citation.xbrl_source_url} label="XBRL source" />
        )}
      </div>
    </article>
  );
}
export function ReportView({
  report,
  embedded = false,
}: {
  report: Report;
  embedded?: boolean;
}) {
  const stats = report.execution_statistics;
  return (
    <article className="report-view">
      {!embedded && (
        <div className="report-top">
          <div>
            <span className="eyebrow">Research report</span>
            <h2>{report.question}</h2>
            <div className="flex flex-wrap gap-2 items-center">
              <StatusBadge status={report.status} />
              {report.companies.map((t) => (
                <span className="ticker-chip" key={t}>
                  {t}
                </span>
              ))}
              <span className="muted">{dateLabel(report.generated_at)}</span>
            </div>
          </div>
          <Button
            variant="secondary"
            className="no-print"
            onClick={() => window.print()}
          >
            <Printer size={16} /> Print / PDF
          </Button>
        </div>
      )}
      {report.status !== "completed" && (
        <Notice>
          {labels(report.status)}. Review the available evidence and limitations
          below.
        </Notice>
      )}
      <section className="report-section">
        <h3>
          <FileText size={18} /> Executive summary
        </h3>
        <div className="markdown">
          <ReactMarkdown
            skipHtml
            allowedElements={[
              "p",
              "em",
              "strong",
              "ul",
              "ol",
              "li",
              "blockquote",
              "code",
              "pre",
              "h1",
              "h2",
              "h3",
              "h4",
              "del",
              "br",
              "hr",
            ]}
            unwrapDisallowed
          >
            {report.executive_summary}
          </ReactMarkdown>
        </div>
      </section>
      {report.reporting_periods.length > 0 && (
        <section className="report-section">
          <h3>Reporting periods</h3>
          <div className="flex gap-2 flex-wrap">
            {report.reporting_periods.map((p, i) => (
              <span className="ticker-chip" key={i}>
                {p.ticker} · FY {p.fiscal_year} · {dateLabel(p.period_end)}
              </span>
            ))}
          </div>
        </section>
      )}
      {report.key_findings.length > 0 && (
        <section className="report-section">
          <h3>Key findings</h3>
          <ul className="findings">
            {report.key_findings.map((item, i) => (
              <li key={i}>{item}</li>
            ))}
          </ul>
        </section>
      )}
      {report.financial_metrics.length > 0 && (
        <section className="report-section">
          <h3>Financial metrics</h3>
          <div className="metric-grid">
            {report.financial_metrics.map((fact, i) => (
              <FinancialMetricCard key={i} fact={fact} metric={fact.metric} />
            ))}
          </div>
        </section>
      )}
      {report.financial_calculations.length > 0 && (
        <section className="report-section">
          <h3>Calculated financial ratios</h3>
          <div className="metric-grid">
            {report.financial_calculations.map((ratio, i) => (
              <FinancialRatioCard key={i} ratio={ratio} />
            ))}
          </div>
        </section>
      )}
      {report.historical_trends.length > 0 && (
        <section className="report-section">
          <h3>Historical trend</h3>
          <TrendChart
            points={report.historical_trends}
            title={labels(
              report.historical_trends.find((p) => p.fact)?.fact?.metric ||
                "Financial trend",
            )}
          />
        </section>
      )}
      {report.company_comparison.length > 0 && (
        <section className="report-section">
          <h3>Company comparison</h3>
          <ComparisonResults entries={report.company_comparison} />
        </section>
      )}
      <section className="report-section">
        <h3>
          <Check size={18} /> Claims and verification
        </h3>
        {!report.verified_claims.length ? (
          <Empty
            title="No verified claims"
            description="The report did not establish supported financial evidence."
          />
        ) : (
          report.verified_claims.map((claim) => (
            <div className="claim" key={claim.claim_id}>
              <StatusBadge status={claim.verification_status || "unverified"} />
              <p>{claim.text}</p>
              <div className="flex gap-2 flex-wrap">
                {claim.citation_ids.map((id) => (
                  <a
                    key={id}
                    className="citation-badge"
                    href={"#citation-" + id}
                  >
                    {id}
                  </a>
                ))}
              </div>
            </div>
          ))
        )}
        {report.verification_summary.length > 0 && (
          <details>
            <summary>
              Verification results ({report.verification_summary.length})
            </summary>
            {report.verification_summary.map((v) => (
              <div className="claim" key={v.claim_id}>
                <StatusBadge status={v.status} />{" "}
                <span>
                  {v.claim_id} · {labels(v.reason)}
                </span>
              </div>
            ))}
          </details>
        )}
      </section>
      <section className="report-section">
        <h3>
          <BookOpen size={18} /> Source citations ({report.citations.length})
        </h3>
        {report.citations.length ? (
          <div className="source-grid">
            {report.citations.map((c) => (
              <CitationCard
                key={c.citation_id}
                citation={c}
                formType={
                  [
                    ...report.financial_metrics,
                    ...report.financial_calculations.flatMap(
                      (ratio) => ratio.source_citations,
                    ),
                  ].find((fact) => fact.accession_number === c.accession_number)
                    ?.form_type
                }
              />
            ))}
          </div>
        ) : (
          <Empty title="No citations available" />
        )}
      </section>
      {[...report.warnings, ...report.limitations].length > 0 && (
        <section className="report-section">
          <h3>Warnings and limitations</h3>
          {[...report.warnings, ...report.limitations].map((item, i) => (
            <Notice key={i}>{item}</Notice>
          ))}
        </section>
      )}
      <section className="report-section">
        <h3>
          <Clock size={18} /> Execution statistics
        </h3>
        <div className="stats-strip">
          {[
            [stats.model_call_count, "Model calls"],
            [stats.tool_call_count, "Tool calls"],
            [stats.evidence_count, "Evidence items"],
            [stats.supported_claim_count, "Supported claims"],
            [stats.rejected_claim_count, "Rejected claims"],
            [(stats.duration_ms / 1000).toFixed(1) + "s", "Duration"],
          ].map(([value, label]) => (
            <div key={label}>
              <strong>{value}</strong>
              <small>{label}</small>
            </div>
          ))}
        </div>
        {report.model_id && <p className="muted">Model: {report.model_id}</p>}
      </section>
    </article>
  );
}

export function BookmarkButton({
  item,
}: {
  item: Pick<HistoryItem, "research_id" | "saved" | "status">;
}) {
  const client = useQueryClient();
  const mutation = useMutation({
    mutationFn: async () => {
      if (item.saved) await endpoints.unsave(item.research_id);
      else await endpoints.save(item.research_id);
    },
    onSuccess: () => {
      notify(
        item.saved ? "Report removed from saved reports." : "Report saved.",
      );
      void client.invalidateQueries({ queryKey: ["history"] });
      void client.invalidateQueries({ queryKey: ["saved"] });
      void client.invalidateQueries({ queryKey: ["conversation"] });
      void client.invalidateQueries({ queryKey: ["job", item.research_id] });
    },
  });
  if (!saveable(item.status)) return null;
  return (
    <div className="bookmark-control">
      <Button
        variant="secondary"
        disabled={mutation.isPending}
        title={item.saved ? "Remove saved report" : "Save report"}
        onClick={() => mutation.mutate()}
      >
        <Bookmark size={15} fill={item.saved ? "currentColor" : "none"} />
        {item.saved ? "Saved" : "Save report"}
      </Button>
      {mutation.isError && <ErrorState error={mutation.error} />}
    </div>
  );
}
export function FeedbackForm({ id }: { id: string }) {
  const existing = useQuery({
    queryKey: ["feedback", id],
    queryFn: async () => {
      try {
        return await endpoints.feedback(id);
      } catch (error) {
        if (
          (error as { response?: { status?: number } }).response?.status === 404
        )
          return null;
        throw error;
      }
    },
    retry: false,
  });
  if (existing.isPending) return <Loading />;
  if (existing.isError)
    return (
      <ErrorState
        error={existing.error}
        retry={() => void existing.refetch()}
      />
    );
  return (
    <FeedbackEditor
      key={existing.data?.updated_at || existing.data?.id || "new"}
      id={id}
      rating={existing.data?.rating || 0}
      comment={existing.data?.comment || ""}
    />
  );
}
function FeedbackEditor({
  id,
  rating,
  comment,
}: {
  id: string;
  rating: number;
  comment: string;
}) {
  const [stars, setStars] = useState(rating);
  const [text, setText] = useState(comment);
  const query = useQueryClient();
  const mutation = useMutation({
    mutationFn: () => endpoints.submitFeedback(id, stars, text),
    onSuccess: () => {
      notify("Research feedback saved.");
      void query.invalidateQueries({ queryKey: ["feedback", id] });
    },
  });
  return (
    <Panel
      title="Rate this research"
      description="Your feedback helps evaluate report usefulness."
    >
      <form
        onSubmit={(e) => {
          e.preventDefault();
          mutation.mutate();
        }}
      >
        <div className="stars" role="group" aria-label="Rating">
          {[1, 2, 3, 4, 5].map((n) => (
            <button
              key={n}
              type="button"
              aria-label={n + " stars"}
              aria-pressed={stars === n}
              onClick={() => setStars(n)}
              className={n <= stars ? "selected" : ""}
            >
              <Star size={26} fill={n <= stars ? "currentColor" : "none"} />
            </button>
          ))}
        </div>
        <label className="field">
          Comment (optional)
          <textarea
            value={text}
            maxLength={2000}
            onChange={(e) => setText(e.target.value)}
            rows={3}
          />
        </label>
        <Button disabled={!stars || mutation.isPending}>
          {rating ? "Update feedback" : "Submit feedback"}
        </Button>
        {mutation.isSuccess && <Notice success>Feedback saved.</Notice>}
        {mutation.isError && <ErrorState error={mutation.error} />}
      </form>
    </Panel>
  );
}
