import { useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { GitCompare, BrainCircuit } from "lucide-react";
import { endpoints } from "../api/endpoints";
import {
  Button,
  Empty,
  ErrorState,
  LinkButton,
  Loading,
  Notice,
  PageHeading,
  Panel,
} from "../components/Common";
import { ComparisonResults } from "../components/Financial";
import { labels, METRICS, YEAR } from "../utils";
export function ComparePage() {
  const companies = useQuery({
    queryKey: ["companies"],
    queryFn: endpoints.companies,
  });
  const [first, setFirst] = useState("AAPL");
  const [second, setSecond] = useState("MSFT");
  const [year, setYear] = useState(YEAR);
  const [metrics, setMetrics] = useState([
    "revenue",
    "net_income",
    "net_profit_margin",
    "free_cash_flow",
  ]);
  const compare = useMutation({
    mutationFn: () => endpoints.compare([first, second], year, metrics),
  });
  const data = compare.data;
  return (
    <>
      <PageHeading
        title="Compare Companies"
        description="Compare company fundamentals using period-aligned SEC financial data."
      />
      <Panel title="Comparison criteria">
        <form
          onSubmit={(e) => {
            e.preventDefault();
            compare.mutate();
          }}
        >
          <div className="form-grid">
            <label className="field">
              First company
              <select value={first} onChange={(e) => setFirst(e.target.value)}>
                {companies.data?.map((c) => (
                  <option key={c.ticker} value={c.ticker}>
                    {c.name} ({c.ticker})
                  </option>
                ))}
              </select>
            </label>
            <label className="field">
              Second company
              <select
                value={second}
                onChange={(e) => setSecond(e.target.value)}
              >
                {companies.data?.map((c) => (
                  <option key={c.ticker} value={c.ticker}>
                    {c.name} ({c.ticker})
                  </option>
                ))}
              </select>
            </label>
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
          </div>
          <fieldset className="metric-select">
            <legend>Financial metrics ({metrics.length}/20)</legend>
            <div className="checkbox-grid">
              {METRICS.map((metric) => (
                <label
                  key={metric}
                  className={metrics.includes(metric) ? "checked" : ""}
                >
                  <input
                    type="checkbox"
                    checked={metrics.includes(metric)}
                    disabled={!metrics.includes(metric) && metrics.length >= 20}
                    onChange={(e) =>
                      setMetrics((old) =>
                        e.target.checked
                          ? [...old, metric]
                          : old.filter((m) => m !== metric),
                      )
                    }
                  />
                  {labels(metric)}
                </label>
              ))}
            </div>
          </fieldset>
          {first === second && <Notice>Select two different companies.</Notice>}
          {companies.isError && <ErrorState error={companies.error} />}
          <Button
            disabled={
              first === second ||
              !metrics.length ||
              compare.isPending ||
              companies.isPending
            }
          >
            <GitCompare size={17} />
            {compare.isPending ? "Comparing…" : "Compare companies"}
          </Button>
        </form>
      </Panel>
      {compare.isPending ? (
        <Loading label="Retrieving financial comparison…" />
      ) : compare.isError ? (
        <ErrorState error={compare.error} />
      ) : data ? (
        <>
          <PageHeading
            title={data.tickers.join(" vs ")}
            description={"Financial comparison · FY " + data.fiscal_year}
            actions={
              <LinkButton
                to={
                  "/research?question=" +
                  encodeURIComponent(
                    "Compare " +
                      data.tickers.join(" and ") +
                      " " +
                      data.comparisons.map((e) => labels(e.metric)).join(", ") +
                      " in FY " +
                      data.fiscal_year,
                  )
                }
                variant="secondary"
              >
                <BrainCircuit size={17} /> Ask AI to analyze
              </LinkButton>
            }
          />
          {data.limitations.map((l, i) => (
            <Notice key={i}>{l}</Notice>
          ))}
          <ComparisonResults entries={data.comparisons} />
        </>
      ) : (
        <Empty
          title="Ready to compare"
          description="Select companies and metrics, then run a comparison."
        />
      )}
    </>
  );
}
