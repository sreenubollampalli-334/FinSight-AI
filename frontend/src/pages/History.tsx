import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Link, useParams } from "react-router-dom";
import {
  ArrowRight,
  BookOpen,
  Bookmark,
  FileText,
  MessageSquare,
  Search,
} from "lucide-react";
import { endpoints } from "../api/endpoints";
import type { HistoryItem } from "../types";
import { dateLabel, labels, saveable } from "../utils";
import {
  Empty,
  ErrorState,
  LinkButton,
  Loading,
  PageHeading,
  Pagination,
  Panel,
  StatusBadge,
} from "../components/Common";
import { BookmarkButton, FeedbackForm, ReportView } from "../components/Report";

export function HistoryTable({ items }: { items: HistoryItem[] }) {
  return (
    <div className="table-scroll">
      <table className="history-table">
        <thead>
          <tr>
            <th>Question / Company</th>
            <th>Status</th>
            <th>Created</th>
            <th>Report</th>
            <th>Actions</th>
          </tr>
        </thead>
        <tbody>
          {items.map((item) => (
            <tr key={item.research_id}>
              <td>
                <strong>{item.question}</strong>
                <div className="flex flex-wrap gap-1">
                  {(item.tickers || []).map((t) => (
                    <span key={t} className="ticker-chip">
                      {t}
                    </span>
                  ))}
                </div>
                {item.summary && (
                  <small className="history-summary">{item.summary}</small>
                )}
              </td>
              <td>
                <StatusBadge status={item.status} />
              </td>
              <td>{dateLabel(item.created_at)}</td>
              <td>
                {item.report_available ? (
                  <Link
                    to={"/reports/" + item.research_id}
                    className="text-link"
                  >
                    <FileText size={15} /> Open report
                  </Link>
                ) : (
                  <span className="muted">Unavailable</span>
                )}
              </td>
              <td>
                <div className="table-actions">
                  {item.conversation_id && (
                    <Link
                      to={"/research/" + item.conversation_id}
                      className="icon-link"
                      aria-label="Open conversation"
                      title="Open conversation"
                    >
                      <MessageSquare size={17} />
                    </Link>
                  )}
                  <BookmarkButton item={item} />
                </div>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
export function HistoryPage() {
  const [search, setSearch] = useState("");
  const [ticker, setTicker] = useState("");
  const [status, setStatus] = useState("");
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");
  const [sort, setSort] = useState("newest");
  const [offset, setOffset] = useState(0);
  const companies = useQuery({
    queryKey: ["companies"],
    queryFn: endpoints.companies,
  });
  const history = useQuery({
    queryKey: [
      "history",
      search,
      ticker,
      status,
      dateFrom,
      dateTo,
      sort,
      offset,
    ],
    queryFn: () =>
      endpoints.history({
        limit: 20,
        offset,
        search: search || undefined,
        ticker: ticker || undefined,
        status: status || undefined,
        date_from: dateFrom || undefined,
        date_to: dateTo || undefined,
        sort,
      }),
  });
  const change = (setter: (v: string) => void, value: string) => {
    setter(value);
    setOffset(0);
  };
  return (
    <>
      <PageHeading
        title="Research History"
        description="Review your previous financial research and active jobs."
        actions={
          <LinkButton to="/research">
            New Research <ArrowRight size={16} />
          </LinkButton>
        }
      />
      <Panel>
        <div className="history-filters">
          <label className="field">
            Search
            <div className="input-icon">
              <Search size={16} />
              <input
                aria-label="Search history"
                value={search}
                onChange={(e) => change(setSearch, e.target.value)}
                placeholder="Search questions"
              />
            </div>
          </label>
          <label className="field">
            Company
            <select
              value={ticker}
              onChange={(e) => change(setTicker, e.target.value)}
            >
              <option value="">All companies</option>
              {companies.data?.map((c) => (
                <option key={c.ticker}>{c.ticker}</option>
              ))}
            </select>
          </label>
          <label className="field">
            Status
            <select
              value={status}
              onChange={(e) => change(setStatus, e.target.value)}
            >
              <option value="">All statuses</option>
              {[
                "queued",
                "running",
                "completed",
                "partial",
                "insufficient_evidence",
                "clarification_required",
                "failed",
                "cancelled",
              ].map((s) => (
                <option value={s} key={s}>
                  {labels(s)}
                </option>
              ))}
            </select>
          </label>
          <label className="field">
            Sort
            <select
              value={sort}
              onChange={(e) => change(setSort, e.target.value)}
            >
              <option value="newest">Newest first</option>
              <option value="oldest">Oldest first</option>
            </select>
          </label>
          <label className="field">
            From
            <input
              type="date"
              value={dateFrom}
              onChange={(e) => change(setDateFrom, e.target.value)}
            />
          </label>
          <label className="field">
            To
            <input
              type="date"
              value={dateTo}
              onChange={(e) => change(setDateTo, e.target.value)}
            />
          </label>
        </div>
        {history.isPending ? (
          <Loading />
        ) : history.isError ? (
          <ErrorState
            error={history.error}
            retry={() => void history.refetch()}
          />
        ) : history.data.items.length ? (
          <>
            <HistoryTable items={history.data.items} />
            <Pagination
              offset={offset}
              limit={20}
              total={history.data.total}
              onChange={setOffset}
            />
          </>
        ) : (
          <Empty
            title="No matching research"
            description="Try changing your filters or start a research job."
          />
        )}
      </Panel>
    </>
  );
}
export function SavedReportsPage() {
  const [offset, setOffset] = useState(0);
  const saved = useQuery({
    queryKey: ["saved", offset],
    queryFn: () => endpoints.saved(offset),
  });
  return (
    <>
      <PageHeading
        title="Saved Reports"
        description="Your bookmarked, completed and partial research reports."
      />
      <Panel
        title="Research library"
        description={
          saved.data ? saved.data.total + " saved reports" : undefined
        }
      >
        {saved.isPending ? (
          <Loading />
        ) : saved.isError ? (
          <ErrorState error={saved.error} retry={() => void saved.refetch()} />
        ) : saved.data.items.length ? (
          <>
            <div className="saved-grid">
              {saved.data.items.map((item) => (
                <article className="saved-card" key={item.research_id}>
                  <div className="flex justify-between items-center">
                    <span className="stat-icon">
                      <Bookmark size={19} fill="currentColor" />
                    </span>
                    <StatusBadge status={item.status} />
                  </div>
                  <h3>{item.question}</h3>
                  <small>
                    {dateLabel(item.created_at)} · {item.tickers.join(", ")}
                  </small>
                  {item.summary && <p>{item.summary}</p>}
                  <div className="flex gap-2 flex-wrap">
                    <LinkButton
                      to={"/reports/" + item.research_id}
                      variant="secondary"
                    >
                      <BookOpen size={15} /> Open report
                    </LinkButton>
                    <BookmarkButton item={item} />
                  </div>
                </article>
              ))}
            </div>
            <Pagination
              offset={offset}
              limit={20}
              total={saved.data.total}
              onChange={setOffset}
            />
          </>
        ) : (
          <Empty
            title="No saved reports yet"
            description="Bookmark useful research to return to it later."
            action={
              <LinkButton to="/history">Browse research history</LinkButton>
            }
          />
        )}
      </Panel>
    </>
  );
}
export function ReportDetailsPage() {
  const { researchId = "" } = useParams();
  const job = useQuery({
    queryKey: ["job", researchId],
    queryFn: () => endpoints.job(researchId),
  });
  const report = useQuery({
    queryKey: ["report", researchId],
    queryFn: () => endpoints.report(researchId),
    enabled: !!job.data?.report_available,
    retry: false,
  });
  return (
    <>
      <PageHeading
        title="Research Report"
        description="Persisted financial research and source evidence"
        actions={
          job.data && (
            <>
              {job.data.conversation_id && (
                <LinkButton
                  to={"/research/" + job.data.conversation_id}
                  variant="secondary"
                >
                  <MessageSquare size={16} /> Continue research
                </LinkButton>
              )}
              {saveable(job.data.status) && <BookmarkButton item={job.data} />}
            </>
          )
        }
      />
      {job.isPending ? (
        <Loading />
      ) : job.isError ? (
        <ErrorState error={job.error} />
      ) : !job.data.report_available ? (
        <Empty
          title="Report unavailable"
          description="The research is still running or ended without a report."
          action={
            job.data.conversation_id ? (
              <LinkButton to={"/research/" + job.data.conversation_id}>
                Open conversation
              </LinkButton>
            ) : undefined
          }
        />
      ) : report.isPending ? (
        <Loading />
      ) : report.isError ? (
        <ErrorState error={report.error} />
      ) : (
        report.data && (
          <>
            <Panel>
              <ReportView report={report.data} />
            </Panel>
            <div className="no-print">
              <FeedbackForm id={researchId} />
            </div>
          </>
        )
      )}
    </>
  );
}
