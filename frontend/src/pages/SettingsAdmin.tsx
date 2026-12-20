import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Navigate, useNavigate } from "react-router-dom";
import { Database, Download, LogOut, Moon, Sun } from "lucide-react";
import { useTheme } from "../context/ThemeContext";
import { useAuth } from "../hooks/useAuth";
import { endpoints } from "../api/endpoints";
import {
  Button,
  Confirm,
  Empty,
  ErrorState,
  Loading,
  Notice,
  PageHeading,
  Panel,
  SourceLink,
  StatusBadge,
} from "../components/Common";
import { dateLabel } from "../utils";
export function SettingsPage() {
  const { session, logout } = useAuth();
  const { theme, toggle } = useTheme();
  const nav = useNavigate();
  const [error, setError] = useState<unknown>(null);
  if (!session) return null;
  return (
    <>
      <PageHeading
        title="Settings"
        description="Your account and workspace preferences."
      />
      <Panel
        title="Account details"
        description="Read-only profile information"
      >
        <div className="settings-profile">
          <span className="avatar large">
            {session.user.full_name.slice(0, 1).toUpperCase()}
          </span>
          <div>
            <h2>{session.user.full_name}</h2>
            <p>{session.user.email}</p>
            <span className="ticker-chip">{session.user.role}</span>
          </div>
        </div>
        <dl className="details-grid">
          <div>
            <dt>Account status</dt>
            <dd>{session.user.is_active ? "Active" : "Inactive"}</dd>
          </div>
          <div>
            <dt>Member since</dt>
            <dd>{dateLabel(session.user.created_at)}</dd>
          </div>
          <div>
            <dt>Session duration</dt>
            <dd>
              {Math.round(session.expires_in / 60)} minute access-token lifetime
            </dd>
          </div>
        </dl>
      </Panel>
      <Panel
        title="Appearance"
        description="Choose the color theme for your workspace."
      >
        <div className="setting-line">
          <div>
            <strong>{theme === "dark" ? "Dark theme" : "Light theme"}</strong>
            <p>Theme preference is stored on this device.</p>
          </div>
          <Button variant="secondary" onClick={toggle}>
            {theme === "dark" ? <Sun size={18} /> : <Moon size={18} />} Switch
            theme
          </Button>
        </div>
      </Panel>
      <Panel title="Session">
        <div className="setting-line">
          <div>
            <strong>Sign out</strong>
            <p>Clear your session and private frontend research data.</p>
          </div>
          <Button
            variant="danger"
            onClick={async () => {
              try {
                await logout();
              } catch (e) {
                setError(e);
              } finally {
                nav("/login", { replace: true });
              }
            }}
          >
            <LogOut size={17} /> Log out
          </Button>
        </div>
        {Boolean(error) && <ErrorState error={error} />}
      </Panel>
    </>
  );
}
export function AdminPage() {
  const { session } = useAuth();
  const [ticker, setTicker] = useState("AAPL");
  const [form, setForm] = useState("10-K");
  const [discovery, setDiscovery] = useState(false);
  const [jobId, setJobId] = useState("");
  const [confirm, setConfirm] = useState<{
    kind: "ingest" | "index";
    id: string;
  } | null>(null);
  const query = useQueryClient();
  const companies = useQuery({
    queryKey: ["companies"],
    queryFn: endpoints.companies,
  });
  const filings = useQuery({
    queryKey: ["admin", "filings", ticker, form],
    queryFn: () => endpoints.filings(ticker, form),
    enabled: discovery && session?.user.role === "ADMIN",
  });
  const documents = useQuery({
    queryKey: ["documents", ticker],
    queryFn: () => endpoints.documents(ticker),
    enabled: session?.user.role === "ADMIN",
  });
  const index = useQuery({
    queryKey: ["admin", "indexing"],
    queryFn: endpoints.indexing,
    enabled: session?.user.role === "ADMIN",
  });
  const ingest = useMutation({
    mutationFn: (id: string) => endpoints.ingest(ticker, form, id),
    onSuccess: (data) => {
      setJobId(data.id);
      void query.invalidateQueries({ queryKey: ["documents", ticker] });
    },
  });
  const job = useQuery({
    queryKey: ["admin", "ingestion", jobId],
    queryFn: () => endpoints.ingestion(jobId),
    enabled: !!jobId,
    refetchInterval: (q) =>
      ["queued", "running"].includes(q.state.data?.status || "queued")
        ? 2000
        : false,
  });
  const indexMutation = useMutation({
    mutationFn: endpoints.indexFiling,
    onSuccess: () =>
      void query.invalidateQueries({ queryKey: ["admin", "indexing"] }),
  });
  if (session?.user.role !== "ADMIN")
    return <Navigate to="/dashboard" replace />;
  return (
    <>
      <PageHeading
        title="Admin Console"
        description="Manage selected SEC filings and vector indexing."
      />
      <Notice>
        Ingestion and indexing are explicit administrator operations. Indexing
        may consume embedding-provider quota.
      </Notice>
      <Panel
        title="Vector collection status"
        action={
          <Button variant="secondary" onClick={() => void index.refetch()}>
            Refresh status
          </Button>
        }
      >
        {index.isPending ? (
          <Loading />
        ) : index.isError ? (
          <ErrorState error={index.error} retry={() => void index.refetch()} />
        ) : (
          <>
            <div className="dashboard-stats">
              <div className="stat-card">
                <Database size={20} />
                <span>Indexed chunks</span>
                <strong>{index.data.total_indexed_chunks}</strong>
              </div>
              <div className="stat-card">
                <span>Indexed companies</span>
                <strong>{index.data.indexed_companies.length}</strong>
              </div>
              <div className="stat-card">
                <span>Indexed filings</span>
                <strong>{index.data.indexed_filings.length}</strong>
              </div>
              <div className="stat-card">
                <span>Vector dimension</span>
                <strong>{index.data.embedding_dimension ?? "—"}</strong>
              </div>
            </div>
            <dl className="details-grid">
              <div>
                <dt>Collection</dt>
                <dd>{index.data.collection_name}</dd>
              </div>
              <div>
                <dt>Embedding model</dt>
                <dd>{index.data.embedding_model}</dd>
              </div>
              <div>
                <dt>Companies</dt>
                <dd>{index.data.indexed_companies.join(", ") || "None"}</dd>
              </div>
            </dl>
          </>
        )}
      </Panel>
      <Panel title="SEC filing discovery">
        <div className="form-grid">
          <label className="field">
            Company
            <select
              value={ticker}
              onChange={(e) => {
                setTicker(e.target.value);
                setDiscovery(false);
              }}
            >
              {companies.data?.map((c) => (
                <option key={c.ticker} value={c.ticker}>
                  {c.ticker} · {c.name}
                </option>
              ))}
            </select>
          </label>
          <label className="field">
            Form type
            <select
              value={form}
              onChange={(e) => {
                setForm(e.target.value);
                setDiscovery(false);
              }}
            >
              <option>10-K</option>
              <option>10-Q</option>
            </select>
          </label>
          <Button
            onClick={() => {
              setDiscovery(true);
              if (discovery) void filings.refetch();
            }}
            disabled={filings.isFetching}
          >
            Discover filings
          </Button>
        </div>
        {discovery &&
          (filings.isPending ? (
            <Loading />
          ) : filings.isError ? (
            <ErrorState error={filings.error} />
          ) : filings.data?.length ? (
            <div className="table-scroll">
              <table>
                <thead>
                  <tr>
                    <th>Form</th>
                    <th>Filing date</th>
                    <th>Accession</th>
                    <th>Source</th>
                    <th>Action</th>
                  </tr>
                </thead>
                <tbody>
                  {filings.data.map((f) => (
                    <tr key={f.accession_number}>
                      <td>{f.form_type}</td>
                      <td>{dateLabel(f.filing_date)}</td>
                      <td>{f.accession_number}</td>
                      <td>
                        <SourceLink url={f.source_url} />
                      </td>
                      <td>
                        <Button
                          variant="secondary"
                          disabled={ingest.isPending}
                          onClick={() =>
                            setConfirm({
                              kind: "ingest",
                              id: f.accession_number,
                            })
                          }
                        >
                          <Download size={15} /> Ingest
                        </Button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <Empty title="No filings discovered" />
          ))}
        {ingest.isError && <ErrorState error={ingest.error} />}{" "}
        {job.data && (
          <div className="notice">
            <div>
              <StatusBadge status={job.data.status} /> Job {job.data.id}
              <p>
                Attempts {job.data.attempts}
                {job.data.error_code ? " · " + job.data.error_code : ""}
              </p>
              <Button
                variant="secondary"
                onClick={() => void documents.refetch()}
              >
                Refresh local documents
              </Button>
            </div>
          </div>
        )}
        {job.isError && <ErrorState error={job.error} />}
      </Panel>
      <Panel
        title="Available local documents"
        action={
          <Button variant="secondary" onClick={() => void documents.refetch()}>
            Refresh
          </Button>
        }
      >
        {documents.isPending ? (
          <Loading />
        ) : documents.isError ? (
          <ErrorState error={documents.error} />
        ) : documents.data.length ? (
          <div className="table-scroll">
            <table>
              <thead>
                <tr>
                  <th>Filing</th>
                  <th>Accession</th>
                  <th>Ingestion status</th>
                  <th>Index status</th>
                  <th>Action</th>
                </tr>
              </thead>
              <tbody>
                {documents.data.map((f) => (
                  <tr key={f.id}>
                    <td>
                      {f.form_type} · {dateLabel(f.filing_date)}
                    </td>
                    <td>{f.accession_number}</td>
                    <td>
                      <StatusBadge status={f.status || "unknown"} />
                    </td>
                    <td>
                      {index.data
                        ? index.data.indexed_filings.includes(
                            f.accession_number,
                          )
                          ? "Indexed"
                          : "Not listed"
                        : "Unavailable"}
                    </td>
                    <td>
                      <Button
                        variant="secondary"
                        disabled={
                          f.status !== "completed" ||
                          indexMutation.isPending ||
                          !f.id
                        }
                        onClick={() => setConfirm({ kind: "index", id: f.id! })}
                      >
                        <Database size={15} /> Index filing
                      </Button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <Empty title="No local filings for this company" />
        )}
        {indexMutation.isPending && (
          <Loading label="Indexing selected filing…" />
        )}
        {indexMutation.isError && <ErrorState error={indexMutation.error} />}{" "}
        {indexMutation.data && (
          <Notice success>
            {indexMutation.data.status} ·{" "}
            {indexMutation.data.newly_indexed_chunks} newly indexed ·{" "}
            {indexMutation.data.failed_chunks} failed chunks.
          </Notice>
        )}
      </Panel>
      {confirm && (
        <Confirm
          title={
            confirm.kind === "ingest"
              ? "Ingest this SEC filing?"
              : "Index this filing?"
          }
          description={
            confirm.kind === "ingest"
              ? "This requests SEC filing data and starts a local ingestion job."
              : "This may use embedding-provider quota. Only the selected filing is indexed."
          }
          confirm="Proceed"
          onClose={() => setConfirm(null)}
          onConfirm={() =>
            confirm.kind === "ingest"
              ? ingest.mutate(confirm.id)
              : indexMutation.mutate(confirm.id)
          }
        />
      )}
    </>
  );
}
