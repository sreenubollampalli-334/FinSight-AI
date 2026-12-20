import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Link,
  useNavigate,
  useParams,
  useSearchParams,
} from "react-router-dom";
import {
  Archive,
  ArrowUp,
  BrainCircuit,
  ChevronDown,
  FileText,
  MessageSquare,
  Plus,
  Pencil,
  Settings2,
  Square,
} from "lucide-react";
import { notify } from "../toast";
import { endpoints } from "../api/endpoints";
import { useAuth } from "../hooks/useAuth";
import { useResearchStream } from "../hooks/useResearchStream";
import { active, dateLabel, labels, YEAR, TODAY } from "../utils";
import type { HistoryItem, Job, ResearchRequest } from "../types";
import {
  Button,
  Confirm,
  Empty,
  ErrorState,
  LinkButton,
  Loading,
  Notice,
  PageHeading,
  Pagination,
  Panel,
  StatusBadge,
} from "../components/Common";
import { BookmarkButton, ReportView } from "../components/Report";
import { Timeline } from "../components/Timeline";
import { suggestions } from "./suggestions";

export function ResearchPage() {
  const { conversationId } = useParams();
  const [params] = useSearchParams();
  const navigate = useNavigate();
  const client = useQueryClient();
  const { session } = useAuth();
  const [question, setQuestion] = useState(params.get("question") || "");
  const [tickers, setTickers] = useState<string[]>(
    params.get("ticker") ? [params.get("ticker")!] : [],
  );
  const [year, setYear] = useState("");
  const [filters, setFilters] = useState(false);
  const [mode, setMode] = useState<"hybrid" | "semantic" | "keyword">("hybrid");
  const [formType, setFormType] = useState("");
  const [section, setSection] = useState("");
  const [accession, setAccession] = useState("");
  const [asOf, setAsOf] = useState("");
  const [startYear, setStartYear] = useState("");
  const [endYear, setEndYear] = useState("");
  const [topK, setTopK] = useState("");
  const [selected, setSelected] = useState<{
    conversation: string;
    id: string;
  } | null>(null);
  const [newJob, setNewJob] = useState<Job | null>(null);
  const [offset, setOffset] = useState(0);
  const [conversationOffset, setConversationOffset] = useState(0);
  const [title, setTitle] = useState("");
  const [rename, setRename] = useState(false);
  const [confirm, setConfirm] = useState<"archive" | "cancel" | null>(null);
  const [sidebar, setSidebar] = useState(true);
  const conversations = useQuery({
    queryKey: ["conversations", conversationOffset],
    queryFn: () => endpoints.conversations(conversationOffset),
  });
  const conversation = useQuery({
    queryKey: ["conversation", conversationId, offset],
    queryFn: () => endpoints.conversation(conversationId!, offset),
    enabled: !!conversationId,
    refetchInterval: (query) =>
      query.state.data?.history.items.some((item) => active(item.status))
        ? 3000
        : false,
  });
  const companies = useQuery({
    queryKey: ["companies"],
    queryFn: endpoints.companies,
  });
  const history = conversation.data?.history.items || [];
  const currentId =
    selected?.conversation === conversationId
      ? selected?.id
      : newJob?.conversation_id === conversationId
        ? newJob?.research_id
        : history[0]?.research_id;
  const job = useQuery({
    queryKey: ["job", currentId],
    queryFn: () => endpoints.job(currentId!),
    enabled: !!currentId,
    initialData:
      newJob?.research_id === currentId ? (newJob ?? undefined) : undefined,
    refetchInterval: (q) =>
      q.state.fetchFailureCount < 3 && active(q.state.data?.status || "running")
        ? 1500
        : false,
  });
  const current = job.data;
  const stream = useResearchStream(
    currentId,
    !!current && active(current.status),
    session?.user.id,
  );
  const persisted = useQuery({
    queryKey: ["events", currentId],
    queryFn: () => endpoints.events(currentId!),
    enabled: !!currentId && !!current,
    refetchInterval: (fetch) =>
      fetch.state.fetchFailureCount < 3 && current && active(current.status)
        ? stream.connection === "polling"
          ? 2500
          : 5000
        : false,
  });
  const eventMap = new Map(
    [...(persisted.data?.events || []), ...stream.events].map((event) => [
      event.sequence,
      event,
    ]),
  );
  const events = [...eventMap.values()].sort((a, b) => a.sequence - b.sequence);
  const report = useQuery({
    queryKey: ["report", currentId],
    queryFn: () => endpoints.report(currentId!),
    enabled: !!currentId && !!current?.report_available,
    retry: false,
  });
  // A location change resets only the new-conversation form, preserving queued job state.
  const locationKey = conversationId || "new:" + params.toString();
  const [previousLocation, setPreviousLocation] = useState(locationKey);
  if (previousLocation !== locationKey) {
    setPreviousLocation(locationKey);
    if (!conversationId) {
      setQuestion(params.get("question") || "");
      setTickers(params.get("ticker") ? [params.get("ticker")!] : []);
      setSelected(null);
      setNewJob(null);
      setYear("");
      setOffset(0);
    }
  }
  const activeJob =
    history.find((item) => active(item.status)) ||
    (current && active(current.status) ? current : undefined);
  const refreshLists = () => {
    void client.invalidateQueries({ queryKey: ["conversation"] });
    void client.invalidateQueries({ queryKey: ["conversations"] });
    void client.invalidateQueries({ queryKey: ["history"] });
  };
  useEffect(() => {
    if (current && !active(current.status)) {
      void client.invalidateQueries({ queryKey: ["conversation"] });
      void client.invalidateQueries({ queryKey: ["history"] });
      void client.invalidateQueries({ queryKey: ["events", currentId] });
    }
  }, [current?.status, currentId, client]); // eslint-disable-line react-hooks/exhaustive-deps
  const submit = useMutation({
    mutationFn: (body: ResearchRequest) => endpoints.submit(body),
    onSuccess: (data) => {
      notify("Research submitted.");
      setNewJob(data);
      setSelected({
        conversation: data.conversation_id || "",
        id: data.research_id,
      });
      setQuestion("");
      setTickers([]);
      setYear("");
      setStartYear("");
      setEndYear("");
      setOffset(0);
      refreshLists();
      if (data.conversation_id)
        navigate("/research/" + data.conversation_id, {
          replace: !conversationId,
        });
    },
  });
  const create = useMutation({
    mutationFn: () => endpoints.createConversation("New research conversation"),
    onSuccess: (data) => {
      setNewJob(null);
      setSelected(null);
      setQuestion("");
      setTickers([]);
      setYear("");
      setOffset(0);
      refreshLists();
      navigate("/research/" + data.id);
    },
  });
  const renameMutation = useMutation({
    mutationFn: () => endpoints.rename(conversationId!, title.trim()),
    onSuccess: () => {
      notify("Conversation renamed.");
      setRename(false);
      refreshLists();
    },
  });
  const archive = useMutation({
    mutationFn: () => endpoints.archive(conversationId!),
    onSuccess: () => {
      notify("Conversation archived.");
      refreshLists();
      navigate("/research");
      setSelected(null);
      setNewJob(null);
    },
  });
  const cancel = useMutation({
    mutationFn: () => endpoints.cancel(currentId!),
    onSuccess: (data) => {
      client.setQueryData(["job", currentId], data);
      refreshLists();
    },
  });
  function send() {
    if (
      !question.trim() ||
      question.length > 2000 ||
      submit.isPending ||
      activeJob
    )
      return;
    const request: ResearchRequest = {
      question: question.trim(),
      retrieval_mode: mode,
    };
    if (conversationId) request.conversation_id = conversationId;
    if (tickers.length) request.tickers = tickers;
    if (year) request.fiscal_year = Number(year);
    if (startYear && endYear) {
      request.start_year = Number(startYear);
      request.end_year = Number(endYear);
    }
    if (formType) request.form_type = formType as "10-K" | "10-Q";
    if (section.trim()) request.section = section.trim();
    if (accession.trim()) request.accession_number = accession.trim();
    if (asOf) request.as_of = asOf;
    if (topK) request.top_k = Number(topK);
    cancel.reset();
    submit.mutate(request);
  }
  const rangeInvalid =
    !!(startYear || endYear) &&
    (!startYear ||
      !endYear ||
      Number(endYear) < Number(startYear) ||
      Number(endYear) - Number(startYear) >= 20 ||
      !!year);
  const validAccession = !accession || /^\d{10}-\d{2}-\d{6}$/.test(accession);
  const savedItem: HistoryItem | undefined = history.find(
    (h) => h.research_id === currentId,
  );
  return (
    <>
      <PageHeading
        title="AI Research"
        description="Ask financial questions and follow the evidence through the agent workflow."
        actions={
          <Button variant="secondary" onClick={() => setSidebar((x) => !x)}>
            <MessageSquare size={16} />
            {sidebar ? "Hide conversations" : "Conversations"}
          </Button>
        }
      />
      <div
        className={
          "research-layout " + (!sidebar ? "without-conversations" : "")
        }
      >
        {sidebar && (
          <aside className="conversation-panel panel">
            <div className="panel-header">
              <h2>Conversations</h2>
              <Button
                variant="ghost"
                aria-label="Create conversation"
                onClick={() => create.mutate()}
                disabled={create.isPending}
              >
                <Plus size={18} />
              </Button>
            </div>
            {create.isError && <ErrorState error={create.error} />}
            <Button
              variant="secondary"
              className="full-width"
              onClick={() => create.mutate()}
              disabled={create.isPending}
            >
              <Plus size={16} /> New conversation
            </Button>
            {conversations.isPending ? (
              <Loading />
            ) : conversations.isError ? (
              <ErrorState
                error={conversations.error}
                retry={() => void conversations.refetch()}
              />
            ) : conversations.data.items.length ? (
              <div className="conversation-list">
                {conversations.data.items.map((item) => (
                  <Link
                    className={conversationId === item.id ? "selected" : ""}
                    key={item.id}
                    to={"/research/" + item.id}
                    onClick={() => {
                      setOffset(0);
                      setSelected(null);
                      setNewJob(null);
                      setQuestion("");
                      setTickers([]);
                      setYear("");
                      setRename(false);
                    }}
                  >
                    <MessageSquare size={17} />
                    <span>
                      {item.title}
                      <small>{dateLabel(item.updated_at)}</small>
                    </span>
                  </Link>
                ))}
              </div>
            ) : (
              <Empty title="No conversations yet" />
            )}
            {conversations.data && conversations.data.total > 30 && (
              <Pagination
                offset={conversationOffset}
                limit={30}
                total={conversations.data.total}
                onChange={setConversationOffset}
              />
            )}
          </aside>
        )}
        <div className="research-main">
          <Panel className="research-question">
            <div className="research-title">
              <div>
                <span className="eyebrow">Research workspace</span>
                <h2>{conversation.data?.title || "New research"}</h2>
              </div>
              {conversationId && conversation.data && (
                <div className="flex gap-1">
                  <Button
                    variant="ghost"
                    aria-label="Rename conversation"
                    onClick={() => {
                      setTitle(conversation.data!.title);
                      setRename(true);
                    }}
                  >
                    <Pencil size={17} />
                  </Button>
                  <Button
                    variant="ghost"
                    aria-label="Archive conversation"
                    disabled={!!activeJob}
                    onClick={() => setConfirm("archive")}
                  >
                    <Archive size={17} />
                  </Button>
                </div>
              )}
            </div>
            {rename && (
              <form
                className="inline-form"
                onSubmit={(e) => {
                  e.preventDefault();
                  renameMutation.mutate();
                }}
              >
                <input
                  aria-label="Conversation title"
                  value={title}
                  maxLength={255}
                  onChange={(e) => setTitle(e.target.value)}
                />
                <Button disabled={!title.trim() || renameMutation.isPending}>
                  Save
                </Button>
                <Button
                  variant="ghost"
                  onClick={() => setRename(false)}
                  type="button"
                >
                  Cancel
                </Button>
              </form>
            )}
            {renameMutation.isError && (
              <ErrorState error={renameMutation.error} />
            )}{" "}
            {archive.isError && <ErrorState error={archive.error} />}
            {conversationId && conversation.isError ? (
              <ErrorState error={conversation.error} />
            ) : (
              <form
                onSubmit={(e) => {
                  e.preventDefault();
                  send();
                }}
              >
                <label className="field">
                  Research question
                  <textarea
                    aria-label="Research question"
                    value={question}
                    maxLength={2000}
                    rows={4}
                    placeholder={
                      conversationId
                        ? "Ask a follow-up question…"
                        : "What would you like to learn about a company?"
                    }
                    onChange={(e) => setQuestion(e.target.value)}
                    required
                  />
                </label>
                <div className="research-filter-row">
                  <label className="field">
                    Company
                    <select
                      aria-label="Company"
                      value={tickers[0] || ""}
                      onChange={(e) =>
                        setTickers(
                          e.target.value
                            ? [
                                e.target.value,
                                ...(tickers[1] && tickers[1] !== e.target.value
                                  ? [tickers[1]]
                                  : []),
                              ]
                            : [],
                        )
                      }
                    >
                      <option value="">Infer from question</option>
                      {companies.data?.map((c) => (
                        <option key={c.ticker} value={c.ticker}>
                          {c.ticker} · {c.name}
                        </option>
                      ))}
                    </select>
                  </label>
                  <label className="field">
                    Compare with
                    <select
                      aria-label="Compare with"
                      value={tickers[1] || ""}
                      disabled={!tickers[0]}
                      onChange={(e) =>
                        setTickers([
                          tickers[0],
                          ...(e.target.value ? [e.target.value] : []),
                        ])
                      }
                    >
                      <option value="">None</option>
                      {companies.data
                        ?.filter((c) => c.ticker !== tickers[0])
                        .map((c) => (
                          <option key={c.ticker} value={c.ticker}>
                            {c.ticker}
                          </option>
                        ))}
                    </select>
                  </label>
                  <label className="field">
                    Fiscal year
                    <select
                      value={year}
                      onChange={(e) => setYear(e.target.value)}
                    >
                      <option value="">Infer</option>
                      {Array.from({ length: 20 }, (_, i) => YEAR - i).map(
                        (y) => (
                          <option key={y}>{y}</option>
                        ),
                      )}
                    </select>
                  </label>
                </div>
                <Button
                  variant="ghost"
                  type="button"
                  onClick={() => setFilters((s) => !s)}
                  aria-expanded={filters}
                >
                  <Settings2 size={16} /> Advanced filters{" "}
                  <ChevronDown size={14} />
                </Button>
                {filters && (
                  <div className="form-grid advanced-filters">
                    <label className="field">
                      Retrieval mode
                      <select
                        value={mode}
                        onChange={(e) => setMode(e.target.value as typeof mode)}
                      >
                        <option value="hybrid">Hybrid</option>
                        <option value="semantic">Semantic</option>
                        <option value="keyword">Keyword</option>
                      </select>
                    </label>
                    <label className="field">
                      Filing form
                      <select
                        value={formType}
                        onChange={(e) => setFormType(e.target.value)}
                      >
                        <option value="">Any</option>
                        <option>10-K</option>
                        <option>10-Q</option>
                      </select>
                    </label>
                    <label className="field">
                      Filing section
                      <input
                        value={section}
                        maxLength={100}
                        onChange={(e) => setSection(e.target.value)}
                        placeholder="Risk factors"
                      />
                    </label>
                    <label className="field">
                      Accession number
                      <input
                        value={accession}
                        onChange={(e) => setAccession(e.target.value)}
                        placeholder="0000000000-00-000000"
                      />
                    </label>
                    <label className="field">
                      As of date
                      <input
                        type="date"
                        max={TODAY}
                        value={asOf}
                        onChange={(e) => setAsOf(e.target.value)}
                      />
                    </label>
                    <label className="field">
                      Evidence limit
                      <input
                        type="number"
                        min={1}
                        max={12}
                        value={topK}
                        onChange={(e) => setTopK(e.target.value)}
                      />
                    </label>
                    <label className="field">
                      Trend start year
                      <input
                        type="number"
                        min={1900}
                        max={2100}
                        value={startYear}
                        onChange={(e) => setStartYear(e.target.value)}
                      />
                    </label>
                    <label className="field">
                      Trend end year
                      <input
                        type="number"
                        min={1900}
                        max={2100}
                        value={endYear}
                        onChange={(e) => setEndYear(e.target.value)}
                      />
                    </label>
                  </div>
                )}
                {rangeInvalid && (
                  <Notice>
                    Choose a valid start and end year, at most 20 years, without
                    a separate fiscal year.
                  </Notice>
                )}
                {!validAccession && (
                  <Notice>Use the SEC accession format shown.</Notice>
                )}
                <div className="submit-row">
                  <small className="muted">
                    {question.length}/2000 characters
                  </small>
                  <Button
                    disabled={
                      submit.isPending ||
                      !question.trim() ||
                      !!activeJob ||
                      rangeInvalid ||
                      !validAccession ||
                      !!conversation.data?.archived
                    }
                  >
                    {submit.isPending ? "Submitting…" : "Submit research"}
                    <ArrowUp size={18} />
                  </Button>
                </div>
              </form>
            )}
            {submit.isError && <ErrorState error={submit.error} />}{" "}
            {activeJob && (
              <Notice>
                One research job may be active in this conversation. You can
                start another conversation while it runs.
              </Notice>
            )}
          </Panel>
          {!currentId && !history.length && (
            <Panel title="Suggested questions">
              <div className="suggestion-list">
                {suggestions.map((s) => (
                  <button key={s.title} onClick={() => setQuestion(s.question)}>
                    <s.icon size={18} />
                    <span>{s.question}</span>
                    <ArrowUp size={15} />
                  </button>
                ))}
              </div>
            </Panel>
          )}
          {conversationId && conversation.isPending && (
            <Loading label="Opening conversation…" />
          )}
          {history.length > 0 && (
            <Panel
              title="Conversation history"
              description="Previously submitted questions and reports"
            >
              <div className="research-history-list">
                {history.map((item) => (
                  <button
                    className={currentId === item.research_id ? "selected" : ""}
                    key={item.research_id}
                    onClick={() => {
                      cancel.reset();
                      setSelected({
                        conversation: conversationId!,
                        id: item.research_id,
                      });
                    }}
                  >
                    <FileText size={18} />
                    <div>
                      <strong>{item.question}</strong>
                      <small>{dateLabel(item.created_at)}</small>
                      {item.summary && currentId !== item.research_id && (
                        <p>{item.summary}</p>
                      )}
                    </div>
                    <StatusBadge status={item.status} />
                  </button>
                ))}
              </div>
              {conversation.data!.history.total > 20 && (
                <Pagination
                  offset={offset}
                  limit={20}
                  total={conversation.data!.history.total}
                  onChange={setOffset}
                />
              )}
            </Panel>
          )}
          {currentId &&
            (job.isPending ? (
              <Loading label="Loading research job…" />
            ) : job.isError ? (
              <ErrorState error={job.error} retry={() => void job.refetch()} />
            ) : (
              current && (
                <Panel className="research-result">
                  <div className="report-top">
                    <div>
                      <h2>{current.question}</h2>
                      <StatusBadge status={current.status} />
                    </div>
                    <div className="flex gap-2 flex-wrap">
                      {active(current.status) ? (
                        <Button
                          variant="danger"
                          disabled={cancel.isPending || cancel.isSuccess}
                          onClick={() => setConfirm("cancel")}
                        >
                          <Square size={14} />
                          {cancel.isSuccess
                            ? "Cancellation requested"
                            : "Cancel research"}
                        </Button>
                      ) : (
                        <>
                          <BookmarkButton
                            item={
                              savedItem
                                ? { ...savedItem, saved: current.saved }
                                : current
                            }
                          />
                          {current.report_available && (
                            <LinkButton
                              to={"/reports/" + current.research_id}
                              variant="secondary"
                            >
                              Open full report
                            </LinkButton>
                          )}
                        </>
                      )}
                    </div>
                  </div>
                  {cancel.isError && <ErrorState error={cancel.error} />}{" "}
                  {cancel.isSuccess && active(current.status) && (
                    <Notice>
                      Cancellation requested. Waiting for the active operation
                      to reach a safe stopping point.
                    </Notice>
                  )}
                  {active(current.status) ? (
                    <div className="research-processing">
                      <BrainCircuit size={32} className="processing-icon" />
                      <h3>{labels(current.status)} research</h3>
                      <p>
                        {stream.connection === "polling"
                          ? "Stream unavailable; checking job status."
                          : "Follow the agent timeline as verified results are collected."}
                      </p>
                    </div>
                  ) : current.report_available ? (
                    report.isPending ? (
                      <Loading label="Loading report…" />
                    ) : report.isError ? (
                      <ErrorState
                        error={report.error}
                        retry={() => void report.refetch()}
                      />
                    ) : (
                      report.data && (
                        <ReportView report={report.data} embedded />
                      )
                    )
                  ) : (
                    <Notice>
                      {labels(current.status)}
                      {current.error_code
                        ? " · " + labels(current.error_code)
                        : ""}
                      . No report is available for this research job.
                    </Notice>
                  )}
                </Panel>
              )
            ))}
        </div>
        <aside className="research-timeline">
          {current ? (
            <Timeline
              status={current.status}
              events={events}
              connection={stream.connection}
            />
          ) : (
            <Panel title="Agent execution">
              <Empty
                title="Awaiting research"
                description="Submit a question to see real agent progress."
              />
            </Panel>
          )}
          {persisted.isError && <ErrorState error={persisted.error} />}
        </aside>
      </div>
      {confirm && (
        <Confirm
          title={
            confirm === "archive" ? "Archive conversation?" : "Cancel research?"
          }
          description={
            confirm === "archive"
              ? "The conversation will be archived. Its research remains in history."
              : "Cancellation is cooperative. An active provider or financial tool operation may finish before stopping."
          }
          confirm={confirm === "archive" ? "Archive" : "Request cancellation"}
          onClose={() => setConfirm(null)}
          onConfirm={() =>
            confirm === "archive" ? archive.mutate() : cancel.mutate()
          }
        />
      )}
    </>
  );
}
