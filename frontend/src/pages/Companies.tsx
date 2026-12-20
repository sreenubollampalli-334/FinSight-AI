import { useState } from "react";
import { useQueries, useQuery } from "@tanstack/react-query";
import { Link, useParams } from "react-router-dom";
import { ArrowRight, BrainCircuit, Search, FileText } from "lucide-react";
import { endpoints } from "../api/endpoints";
import { CompanyMark } from "./Dashboard";
import {
  Empty,
  ErrorState,
  LinkButton,
  Loading,
  Notice,
  PageHeading,
  Panel,
  SourceLink,
  StatusBadge,
} from "../components/Common";
import {
  FinancialMetricCard,
  FinancialMetricTable,
  FinancialRatioCard,
  TrendChart,
  ProfitMarginChart,
} from "../components/Financial";
import { dateLabel, YEAR } from "../utils";
export function CompaniesPage() {
  const [search, setSearch] = useState("");
  const companies = useQuery({
    queryKey: ["companies"],
    queryFn: endpoints.companies,
  });
  return (
    <>
      <PageHeading
        title="Company Explorer"
        description="Explore supported companies and their SEC-reported financial fundamentals."
      />
      <div className="search-bar">
        <Search size={18} />
        <input
          placeholder="Search company or ticker"
          aria-label="Search companies"
          value={search}
          onChange={(e) => setSearch(e.target.value)}
        />
      </div>
      {companies.isPending ? (
        <Loading />
      ) : companies.isError ? (
        <ErrorState
          error={companies.error}
          retry={() => void companies.refetch()}
        />
      ) : (
        <div className="companies-grid">
          {companies.data
            .filter((c) =>
              (c.name + " " + c.ticker)
                .toLowerCase()
                .includes(search.toLowerCase()),
            )
            .map((c) => (
              <Link
                className="company-card"
                key={c.ticker}
                to={"/companies/" + c.ticker}
              >
                <CompanyMark ticker={c.ticker} />
                <span className="ticker-chip">{c.ticker}</span>
                <h2>{c.name}</h2>
                <p>CIK {c.cik}</p>
                <div>
                  <span>Explore financials and filings</span>
                  <ArrowRight size={17} />
                </div>
              </Link>
            ))}
        </div>
      )}
      {companies.data &&
        !companies.data.some((c) =>
          (c.name + " " + c.ticker)
            .toLowerCase()
            .includes(search.toLowerCase()),
        ) && <Empty title="No matching companies" />}
      <Notice>
        Company coverage indicates supported identifiers. Filing availability,
        financial facts and document indexing vary by company and period.
      </Notice>
    </>
  );
}
export function CompanyDetailsPage() {
  const { ticker = "" } = useParams();
  const [year, setYear] = useState(YEAR);
  const [form, setForm] = useState<"10-K" | "10-Q">("10-K");
  const company = useQuery({
    queryKey: ["company", ticker],
    queryFn: () => endpoints.company(ticker),
    enabled: !!ticker,
  });
  const metrics = useQuery({
    queryKey: ["metrics", ticker, year],
    queryFn: () => endpoints.metrics(ticker, year),
    enabled: !!company.data,
  });
  const ratios = useQuery({
    queryKey: ["ratios", ticker, year],
    queryFn: () => endpoints.ratios(ticker, year),
    enabled: !!company.data,
  });
  const revenue = useQuery({
    queryKey: ["trend", ticker, "revenue", year - 4, year],
    queryFn: () => endpoints.trend(ticker, "revenue", year - 4, year),
    enabled: !!company.data,
  });
  const income = useQuery({
    queryKey: ["trend", ticker, "net_income", year - 4, year],
    queryFn: () => endpoints.trend(ticker, "net_income", year - 4, year),
    enabled: !!company.data,
  });
  const margins = useQueries({
    queries: [year - 2, year - 1].map((y) => ({
      queryKey: ["ratios", ticker, y],
      queryFn: () => endpoints.ratios(ticker, y),
      enabled: !!company.data,
    })),
  });
  const cash = useQuery({
    queryKey: ["trend", ticker, "operating_cash_flow", year - 4, year],
    queryFn: () =>
      endpoints.trend(ticker, "operating_cash_flow", year - 4, year),
    enabled: !!company.data,
  });
  const stored = useQuery({
    queryKey: ["documents", ticker],
    queryFn: () => endpoints.documents(ticker),
    enabled: !!company.data,
  });
  const filings = useQuery({
    queryKey: ["filings", ticker, form],
    queryFn: () => endpoints.filings(ticker, form),
    enabled: !!company.data,
  });
  if (company.isPending) return <Loading />;
  if (company.isError) return <ErrorState error={company.error} />;
  return (
    <>
      <PageHeading
        title={company.data!.name}
        description={ticker + " · SEC filing research"}
        actions={
          <LinkButton
            to={
              "/research?ticker=" +
              ticker +
              "&question=" +
              encodeURIComponent(
                "Analyze " +
                  company.data!.name +
                  " financial performance in FY " +
                  year,
              )
            }
          >
            <BrainCircuit size={18} /> Ask AI about this company
          </LinkButton>
        }
      />
      <div className="company-toolbar">
        <CompanyMark ticker={ticker} />
        <label className="field">
          Fiscal year
          <select
            value={year}
            onChange={(e) => setYear(Number(e.target.value))}
          >
            {Array.from({ length: 20 }, (_, i) => YEAR - i).map((y) => (
              <option key={y}>{y}</option>
            ))}
          </select>
        </label>
        <span className="muted">Company CIK {company.data!.cik}</span>
      </div>
      <Panel
        title="Financial overview"
        description={"Reported financial facts · FY " + year}
      >
        {metrics.isPending ? (
          <Loading />
        ) : metrics.isError ? (
          <ErrorState
            error={metrics.error}
            retry={() => void metrics.refetch()}
          />
        ) : (
          <>
            <div className="metric-grid">
              {[
                "revenue",
                "net_income",
                "gross_profit",
                "operating_income",
                "total_assets",
                "total_liabilities",
                "operating_cash_flow",
                "cash_and_cash_equivalents",
              ].map((m) => (
                <FinancialMetricCard
                  key={m}
                  metric={m}
                  fact={
                    metrics.data.metrics.find((x) => x.metric === m)?.fact ||
                    null
                  }
                />
              ))}
            </div>
            {metrics.data.limitations.map((m, i) => (
              <Notice key={i}>{m}</Notice>
            ))}
            <details className="table-details">
              <summary>View full financial metrics</summary>
              <FinancialMetricTable metrics={metrics.data.metrics} />
            </details>
          </>
        )}
      </Panel>
      <div className="dashboard-grid">
        {[
          [revenue, "Revenue trend"],
          [income, "Net income trend"],
          [cash, "Operating cash flow"],
        ].map(([query, title], i) => {
          const q = query as typeof revenue;
          return (
            <Panel key={i} title={String(title)}>
              {q.isPending ? (
                <Loading />
              ) : q.isError ? (
                <ErrorState error={q.error} retry={() => void q.refetch()} />
              ) : (
                <TrendChart
                  points={q.data!.points}
                  title={String(title)}
                  ticker={ticker}
                />
              )}
            </Panel>
          );
        })}
        <Panel
          title="Net profit margin trend"
          description="Backend-calculated annual net profit margin."
        >
          {margins.some((q) => q.isPending) || ratios.isPending ? (
            <Loading />
          ) : (
            <>
              <ProfitMarginChart
                ticker={ticker}
                years={[
                  ...margins.map((q, i) => ({
                    year: year - 2 + i,
                    ratio: q.data?.ratios.find(
                      (r) => r.metric === "net_profit_margin",
                    ),
                  })),
                  {
                    year,
                    ratio: ratios.data?.ratios.find(
                      (r) => r.metric === "net_profit_margin",
                    ),
                  },
                ]}
              />
              {(margins.some((q) => q.isError) || ratios.isError) && (
                <Notice>Some fiscal-year ratios are unavailable.</Notice>
              )}
            </>
          )}
        </Panel>
      </div>
      <Panel
        title="Financial ratios and calculations"
        description="Calculated from the backend's period-aligned financial facts."
      >
        {ratios.isPending ? (
          <Loading />
        ) : ratios.isError ? (
          <ErrorState
            error={ratios.error}
            retry={() => void ratios.refetch()}
          />
        ) : (
          <>
            <div className="metric-grid">
              {ratios.data.ratios.map((r) => (
                <FinancialRatioCard ratio={r} key={r.metric} />
              ))}
            </div>
            {ratios.data.limitations.map((m, i) => (
              <Notice key={i}>{m}</Notice>
            ))}
          </>
        )}
      </Panel>
      <Panel
        title="SEC filings"
        description="Discover recent filings and review documents available locally."
        action={
          <select
            aria-label="Filing form"
            value={form}
            onChange={(e) => setForm(e.target.value as "10-K" | "10-Q")}
          >
            <option>10-K</option>
            <option>10-Q</option>
          </select>
        }
      >
        {filings.isPending ? (
          <Loading />
        ) : filings.isError ? (
          <ErrorState
            error={filings.error}
            retry={() => void filings.refetch()}
          />
        ) : filings.data.length ? (
          <div className="table-scroll">
            <table>
              <thead>
                <tr>
                  <th>Form</th>
                  <th>Filing date</th>
                  <th>Period end</th>
                  <th>Accession</th>
                  <th>Local availability</th>
                  <th>Source</th>
                </tr>
              </thead>
              <tbody>
                {filings.data.map((f) => (
                  <tr key={f.accession_number}>
                    <td>
                      <FileText size={15} className="inline" /> {f.form_type}
                    </td>
                    <td>{dateLabel(f.filing_date)}</td>
                    <td>{dateLabel(f.period_end)}</td>
                    <td>{f.accession_number}</td>
                    <td>
                      {stored.data?.find(
                        (s) => s.accession_number === f.accession_number,
                      )?.status ? (
                        <StatusBadge
                          status={
                            stored.data.find(
                              (s) => s.accession_number === f.accession_number,
                            )!.status!
                          }
                        />
                      ) : (
                        <span className="muted">Not confirmed</span>
                      )}
                    </td>
                    <td>
                      <SourceLink url={f.source_url} />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <Empty title="No filings discovered" />
        )}
        <p className="muted">
          Document ingestion and vector indexing are separately managed by
          administrators.
        </p>
      </Panel>
    </>
  );
}
