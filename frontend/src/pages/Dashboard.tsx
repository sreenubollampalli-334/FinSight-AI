import { useQuery } from "@tanstack/react-query";
import {
  ArrowRight,
  ArrowUpRight,
  Bookmark,
  Building2,
  CheckCircle2,
  FileText,
  Plus,
  BrainCircuit,
  GitCompare,
  TrendingUp,
  ShieldCheck,
} from "lucide-react";
import { Link } from "react-router-dom";
import { useAuth } from "../hooks/useAuth";
import { endpoints } from "../api/endpoints";
import {
  Button,
  Empty,
  ErrorState,
  LinkButton,
  Loading,
  PageHeading,
  Panel,
  StatusBadge,
} from "../components/Common";
import { TrendChart } from "../components/Financial";
import { dateLabel, YEAR } from "../utils";
export const suggestions = [
  {
    title: "Apple financial performance",
    question: "What was Apple's revenue in fiscal year 2026?",
    icon: TrendingUp,
  },
  {
    title: "Compare Apple and Microsoft",
    question: "Compare Apple and Microsoft net profit margins in FY 2026.",
    icon: GitCompare,
  },
  {
    title: "Explore company risk factors",
    question: "What are Apple's major supply-chain risks?",
    icon: ShieldCheck,
  },
  {
    title: "Historical revenue growth",
    question: "Analyze Apple's revenue growth from 2024 to 2026.",
    icon: BrainCircuit,
  },
];
export function CompanyMark({ ticker }: { ticker: string }) {
  return (
    <span className={"company-mark company-" + ticker}>
      {ticker.slice(0, 1)}
    </span>
  );
}
export function DashboardPage() {
  const { session } = useAuth();
  const history = useQuery({
    queryKey: ["history", "dashboard"],
    queryFn: () => endpoints.history({ limit: 6 }),
  });
  const completed = useQuery({
    queryKey: ["history", "completed-count"],
    queryFn: () => endpoints.history({ limit: 1, status: "completed" }),
  });
  const saved = useQuery({
    queryKey: ["saved", "count"],
    queryFn: () => endpoints.saved(0, 1),
  });
  const companies = useQuery({
    queryKey: ["companies"],
    queryFn: endpoints.companies,
  });
  const trend = useQuery({
    queryKey: ["trend", "AAPL", "revenue", YEAR - 2, YEAR],
    queryFn: () => endpoints.trend("AAPL", "revenue", YEAR - 2, YEAR),
    staleTime: 120000,
  });
  const stats = [
    { title: "Total research", value: history.data?.total, icon: FileText },
    {
      title: "Completed research",
      value: completed.data?.total,
      icon: CheckCircle2,
    },
    { title: "Saved reports", value: saved.data?.total, icon: Bookmark },
    {
      title: "Supported companies",
      value: companies.data?.length,
      icon: Building2,
    },
  ];
  return (
    <>
      <PageHeading
        title={"Welcome, " + session?.user.full_name.split(" ")[0]}
        description="Your financial research workspace"
        actions={
          <LinkButton to="/research">
            <Plus size={17} /> New Research
          </LinkButton>
        }
      />
      <div className="dashboard-stats">
        {stats.map((stat) => (
          <article className="stat-card" key={stat.title}>
            <span className="stat-icon">
              <stat.icon size={20} />
            </span>
            <span>{stat.title}</span>
            <strong>{stat.value ?? "—"}</strong>
          </article>
        ))}
      </div>
      <div className="dashboard-grid">
        <Panel
          title="Apple revenue trend"
          description={
            "Historical fiscal-year revenue · FY " + (YEAR - 2) + "–" + YEAR
          }
          action={
            <Link to="/companies/AAPL" className="text-link">
              Open company <ArrowUpRight size={14} />
            </Link>
          }
        >
          {trend.isPending ? (
            <Loading />
          ) : trend.isError ? (
            <ErrorState
              error={trend.error}
              retry={() => void trend.refetch()}
            />
          ) : (
            <TrendChart
              points={trend.data.points}
              title="Revenue"
              ticker="AAPL"
            />
          )}
        </Panel>
        <Panel
          title="Quick research"
          description="Start with a financial question"
        >
          <div className="quick-list">
            {suggestions.map((s) => (
              <Link
                key={s.title}
                to={"/research?question=" + encodeURIComponent(s.question)}
              >
                <span className="quick-icon">
                  <s.icon size={18} />
                </span>
                <div>
                  <strong>{s.title}</strong>
                  <small>{s.question}</small>
                </div>
                <ArrowRight size={16} />
              </Link>
            ))}
          </div>
        </Panel>
      </div>
      <div className="dashboard-grid">
        <Panel
          title="Recent research"
          description="Your latest research activity"
          action={
            <Link to="/history" className="text-link">
              View history <ArrowRight size={14} />
            </Link>
          }
        >
          {history.isPending ? (
            <Loading />
          ) : history.isError ? (
            <ErrorState
              error={history.error}
              retry={() => void history.refetch()}
            />
          ) : history.data.items.length ? (
            <div className="recent-list">
              {history.data.items.map((item) => (
                <Link
                  to={
                    item.conversation_id
                      ? "/research/" + item.conversation_id
                      : "/reports/" + item.research_id
                  }
                  key={item.research_id}
                >
                  <span className="recent-icon">
                    <FileText size={19} />
                  </span>
                  <div>
                    <strong>{item.question}</strong>
                    <small>
                      {dateLabel(item.created_at)} ·{" "}
                      {item.tickers.join(", ") || "Financial research"}
                    </small>
                  </div>
                  <StatusBadge status={item.status} />
                </Link>
              ))}
            </div>
          ) : (
            <Empty
              title="Your research starts here"
              description="Ask a financial question to generate your first report."
              action={<LinkButton to="/research">Start research</LinkButton>}
            />
          )}
        </Panel>
        <Panel
          title="Company coverage"
          description="Supported companies · SEC filings"
          action={
            <Link to="/companies" className="text-link">
              Explore <ArrowRight size={14} />
            </Link>
          }
        >
          {companies.isPending ? (
            <Loading />
          ) : companies.isError ? (
            <ErrorState error={companies.error} />
          ) : (
            <div className="company-list">
              {companies.data.map((company) => (
                <Link key={company.ticker} to={"/companies/" + company.ticker}>
                  <CompanyMark ticker={company.ticker} />
                  <div>
                    <strong>{company.name}</strong>
                    <small>{company.ticker}</small>
                  </div>
                  <ArrowUpRight size={15} />
                </Link>
              ))}
            </div>
          )}
        </Panel>
      </div>
      {(completed.isError || saved.isError) && (
        <div className="inline">
          <Button
            variant="ghost"
            onClick={() => {
              void completed.refetch();
              void saved.refetch();
            }}
          >
            Retry unavailable statistics
          </Button>
        </div>
      )}
    </>
  );
}
