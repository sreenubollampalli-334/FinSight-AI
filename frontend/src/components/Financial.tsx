import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { ChevronDown } from "lucide-react";
import type {
  ComparisonEntry,
  Fact,
  FactResult,
  FinancialCitation,
  Ratio,
  TrendPoint,
} from "../types";
import { dateLabel, formatValue, labels } from "../utils";
import { Empty, Panel, SourceLink, StatusBadge, Notice } from "./Common";

export function FinancialSourceDetails({
  source,
}: {
  source: FinancialCitation;
}) {
  return (
    <div className="citation-mini">
      <span>
        {source.ticker} · {source.form_type} · {dateLabel(source.period_end)}
      </span>
      <small>
        {source.xbrl_tag} · {source.accession_number}
      </small>
      <div className="flex gap-3 flex-wrap">
        <SourceLink url={source.source_url} />
        <SourceLink url={source.xbrl_source_url} label="XBRL source" />
      </div>
    </div>
  );
}
export function MissingDataState() {
  return <span className="muted">Unavailable</span>;
}
export function FinancialMetricCard({
  fact,
  metric,
}: {
  fact: Fact | null;
  metric: string;
}) {
  return (
    <article className="metric-card">
      <span>{labels(metric)}</span>
      <strong title={fact?.value}>
        {fact ? (
          formatValue(fact.value, fact.unit, fact.currency)
        ) : (
          <MissingDataState />
        )}
      </strong>
      <small>
        {fact
          ? fact.ticker + " · FY " + fact.fiscal_year
          : "No reported fact available"}
      </small>
      {fact && <SourceLink url={fact.source_url} label="Source" />}
    </article>
  );
}
export function FormulaDetails({ ratio }: { ratio: Ratio }) {
  return (
    <details className="formula">
      <summary>
        Formula and source inputs <ChevronDown size={14} />
      </summary>
      <code>{ratio.formula}</code>
      {Object.entries(ratio.input_facts).map(([name, fact]) => (
        <div key={name}>
          <b>{labels(name)}</b> ·{" "}
          {formatValue(fact.value, fact.unit, fact.currency, false)}
          <FinancialSourceDetails source={fact} />
        </div>
      ))}
      {ratio.source_citations.map((source, index) => (
        <FinancialSourceDetails key={index} source={source} />
      ))}
      {[...ratio.warnings, ...ratio.limitations].map((item, i) => (
        <p className="muted" key={i}>
          {item}
        </p>
      ))}
    </details>
  );
}
export function FinancialRatioCard({ ratio }: { ratio: Ratio }) {
  return (
    <article className="metric-card">
      <span>{labels(ratio.metric)}</span>
      <strong title={ratio.value ?? ""}>
        {formatValue(ratio.value, ratio.unit)}
      </strong>
      <small>
        {ratio.ticker} · {labels(ratio.status)}
      </small>
      <FormulaDetails ratio={ratio} />
    </article>
  );
}
export function FinancialMetricTable({ metrics }: { metrics: FactResult[] }) {
  return (
    <div className="table-scroll">
      <table>
        <thead>
          <tr>
            <th>Metric</th>
            <th>Value</th>
            <th>Status</th>
            <th>Evidence</th>
          </tr>
        </thead>
        <tbody>
          {metrics.map((item) => (
            <tr key={item.metric}>
              <td>{labels(item.metric)}</td>
              <td className="numeric" title={item.fact?.value}>
                {formatValue(
                  item.fact?.value,
                  item.fact?.unit,
                  item.fact?.currency,
                )}
              </td>
              <td>
                <StatusBadge status={item.status} />
                {item.warnings.map((warning, i) => (
                  <small className="block muted" key={i}>
                    {warning}
                  </small>
                ))}
              </td>
              <td>
                {item.fact ? (
                  <details>
                    <summary>Source details</summary>
                    <FinancialSourceDetails source={item.fact} />
                  </details>
                ) : (
                  <MissingDataState />
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
export function TrendChart({
  points,
  title,
  ticker,
  sources,
}: {
  points: TrendPoint[];
  title: string;
  ticker?: string;
  sources?: Record<number, FinancialCitation[]>;
}) {
  const unit = points.find((p) => p.value !== null)?.unit;
  const data = points.map((p) => ({
    year: "FY " + p.fiscal_year,
    value:
      p.value === null || !Number.isFinite(Number(p.value))
        ? null
        : Number(p.value),
    raw: p.value,
  }));
  if (!data.some((item) => item.value !== null))
    return (
      <Empty
        title="No financial values available"
        description="Select another fiscal period."
      />
    );
  return (
    <div aria-label={title + " historical financial chart"}>
      <div className="chart">
        <ResponsiveContainer width="100%" height="100%">
          <AreaChart
            data={data}
            margin={{ top: 15, right: 14, left: 6, bottom: 5 }}
          >
            <CartesianGrid stroke="var(--border)" vertical={false} />
            <XAxis
              dataKey="year"
              stroke="var(--muted)"
              tick={{ fontSize: 11 }}
            />
            <YAxis
              width={72}
              stroke="var(--muted)"
              tickFormatter={(v) => formatValue(v, unit)}
              tick={{ fontSize: 11 }}
            />
            <Tooltip
              formatter={(v) => formatValue(Number(v), unit)}
              contentStyle={{
                background: "var(--surface)",
                border: "1px solid var(--border)",
                borderRadius: 8,
                color: "var(--text)",
              }}
            />
            <Area
              isAnimationActive={false}
              type="linear"
              dataKey="value"
              name={ticker || title}
              stroke="var(--accent)"
              fill="var(--accent-soft)"
              strokeWidth={2.5}
              connectNulls={false}
              dot={{ r: 3, fill: "var(--accent)" }}
            />
          </AreaChart>
        </ResponsiveContainer>
      </div>
      <details className="chart-summary">
        <summary>Chart values and sources</summary>
        <div className="table-scroll">
          <table>
            <thead>
              <tr>
                <th>Fiscal year</th>
                <th>{title}</th>
                <th>Source</th>
              </tr>
            </thead>
            <tbody>
              {points.map((p) => (
                <tr key={p.fiscal_year}>
                  <td>{p.fiscal_year}</td>
                  <td>{formatValue(p.value, p.unit)}</td>
                  <td>
                    {p.fact ? (
                      <SourceLink url={p.fact.source_url} />
                    ) : sources?.[p.fiscal_year]?.length ? (
                      sources[p.fiscal_year].map((c, i) => (
                        <div key={i}>
                          <SourceLink url={c.source_url} />
                        </div>
                      ))
                    ) : (
                      <MissingDataState />
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </details>
    </div>
  );
}
export function ComparisonResults({ entries }: { entries: ComparisonEntry[] }) {
  return (
    <>
      <div className="comparison-grid">
        {entries.map((entry) => (
          <article className="metric-card" key={entry.metric}>
            <span>{labels(entry.metric)}</span>
            <div className="comparison-values">
              <div>
                <small>{entry.first.ticker}</small>
                <strong>
                  {formatValue(entry.first.value, entry.first.unit)}
                </strong>
              </div>
              <div>
                <small>{entry.second.ticker}</small>
                <strong>
                  {formatValue(entry.second.value, entry.second.unit)}
                </strong>
              </div>
            </div>
            <small>
              Difference: {formatValue(entry.difference, entry.unit)}
            </small>
            {entry.status !== "completed" && (
              <StatusBadge status={entry.status} />
            )}
          </article>
        ))}
      </div>
      <Panel
        title="Comparison by metric"
        description="Each chart uses the backend-reported unit and an independent scale."
      >
        <div className="comparison-grid">
          {entries.map((entry) => (
            <div key={entry.metric} className="comparison-chart">
              <h3>{labels(entry.metric)}</h3>
              <div className="chart compact">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart
                    data={[
                      {
                        metric: labels(entry.metric),
                        [entry.first.ticker]:
                          entry.first.value === null
                            ? null
                            : Number(entry.first.value),
                        [entry.second.ticker]:
                          entry.second.value === null
                            ? null
                            : Number(entry.second.value),
                      },
                    ]}
                  >
                    <CartesianGrid stroke="var(--border)" vertical={false} />
                    <XAxis hide dataKey="metric" />
                    <YAxis
                      width={75}
                      tickFormatter={(v) => formatValue(v, entry.unit)}
                      stroke="var(--muted)"
                      tick={{ fontSize: 10 }}
                    />
                    <Tooltip
                      formatter={(v) => formatValue(Number(v), entry.unit)}
                      contentStyle={{
                        background: "var(--surface)",
                        border: "1px solid var(--border)",
                      }}
                    />
                    <Legend />
                    <Bar
                      isAnimationActive={false}
                      dataKey={entry.first.ticker}
                      fill="#10b981"
                      radius={[4, 4, 0, 0]}
                    />
                    <Bar
                      isAnimationActive={false}
                      dataKey={entry.second.ticker}
                      fill="#3b82f6"
                      radius={[4, 4, 0, 0]}
                    />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>
          ))}
        </div>
      </Panel>
      <Panel title="Financial comparison and sources">
        <div className="table-scroll">
          <table>
            <thead>
              <tr>
                <th>Metric</th>
                <th>{entries[0]?.first.ticker}</th>
                <th>{entries[0]?.second.ticker}</th>
                <th>Difference</th>
                <th>Period alignment</th>
              </tr>
            </thead>
            <tbody>
              {entries.map((entry) => (
                <tr key={entry.metric}>
                  <td>
                    {labels(entry.metric)}
                    <br />
                    <StatusBadge status={entry.status} />
                  </td>
                  {[entry.first, entry.second].map((v) => (
                    <td key={v.ticker}>
                      {formatValue(v.value, v.unit)}
                      <small className="block muted">
                        {dateLabel(v.reporting_period?.period_end)}
                      </small>
                      {"fact" in v.evidence ? (
                        v.evidence.fact && (
                          <FinancialSourceDetails source={v.evidence.fact} />
                        )
                      ) : (
                        <FormulaDetails ratio={v.evidence} />
                      )}
                    </td>
                  ))}
                  <td>{formatValue(entry.difference, entry.unit)}</td>
                  <td>
                    {entry.period_aligned === null
                      ? "Unspecified"
                      : entry.period_aligned
                        ? "Aligned"
                        : "Different period ends"}
                    {entry.limitations.map((item, i) => (
                      <small key={i} className="block muted">
                        {item}
                      </small>
                    ))}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {entries.some((e) => e.period_aligned === false) && (
          <Notice>
            Companies may use different fiscal year end dates. Compare the
            reporting periods alongside the values.
          </Notice>
        )}
      </Panel>
    </>
  );
}

export function ProfitMarginChart({
  years,
  ticker,
}: {
  years: { year: number; ratio: Ratio | undefined }[];
  ticker: string;
}) {
  const points = years.map(({ year, ratio }) => ({
    fiscal_year: year,
    reporting_period: ratio?.reporting_period || null,
    value: ratio?.value ?? null,
    unit: ratio?.unit || "%",
    status: ratio?.status || "insufficient_data",
    fact: null,
    year_over_year_growth: null,
    warnings: ratio?.warnings || [],
  }));
  const sources = Object.fromEntries(
    years.map(({ year, ratio }) => [year, ratio?.source_citations || []]),
  );
  return (
    <TrendChart
      points={points}
      title="Net profit margin"
      ticker={ticker}
      sources={sources}
    />
  );
}
