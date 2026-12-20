export const labels = (value: string) =>
  value.replace(/_/g, " ").replace(/\b\w/g, (word) => word.toUpperCase());
export function formatValue(
  value: string | number | null | undefined,
  unit?: string | null,
  currency?: string | null,
  compact = true,
) {
  if (value === null || value === undefined || value === "")
    return "Unavailable";
  const number = Number(value);
  if (!Number.isFinite(number)) return "Unavailable";
  if (unit === "%")
    return (
      new Intl.NumberFormat("en-US", { maximumFractionDigits: 2 }).format(
        number,
      ) + "%"
    );
  if (unit === "ratio")
    return (
      new Intl.NumberFormat("en-US", { maximumFractionDigits: 3 }).format(
        number,
      ) + "×"
    );
  const code =
    currency ||
    (unit && /^[A-Z]{3}$/.test(unit)
      ? unit
      : unit === "USD/shares"
        ? "USD"
        : undefined);
  const options: Intl.NumberFormatOptions = {
    minimumFractionDigits: compact ? 0 : undefined,
    maximumFractionDigits: compact && Math.abs(number) >= 1000000 ? 2 : 4,
    notation: compact && Math.abs(number) >= 1000000 ? "compact" : "standard",
  };
  if (code && /^[A-Z]{3}$/.test(code)) {
    options.style = "currency";
    options.currency = code;
  }
  return (
    new Intl.NumberFormat("en-US", options).format(number) +
    (unit && !code && unit !== "pure"
      ? " " + unit
      : unit?.includes("/share")
        ? "/share"
        : "")
  );
}
export function dateLabel(value: string | null | undefined) {
  if (!value) return "—";
  const date = new Date(
    value.length === 10
      ? value + "T00:00:00Z"
      : /Z$|[+-]\d\d:\d\d$/.test(value)
        ? value
        : value + "Z",
  );
  return Number.isNaN(date.valueOf())
    ? "—"
    : date.toLocaleDateString("en-US", {
        month: "short",
        day: "numeric",
        year: "numeric",
        timeZone: "UTC",
      });
}
export function safeSource(value: string | null | undefined) {
  if (!value) return null;
  try {
    const url = new URL(value);
    return url.protocol === "https:" &&
      (url.hostname === "sec.gov" || url.hostname.endsWith(".sec.gov")) &&
      !url.username &&
      !url.password
      ? url.href
      : null;
  } catch {
    return null;
  }
}
export const active = (status: string) =>
  status === "queued" || status === "running";
export const saveable = (status: string) =>
  status === "completed" || status === "partial";
export const METRICS = [
  "revenue",
  "net_income",
  "gross_profit",
  "operating_income",
  "total_assets",
  "total_liabilities",
  "current_assets",
  "current_liabilities",
  "stockholders_equity",
  "cash_and_cash_equivalents",
  "operating_cash_flow",
  "capital_expenditure",
  "short_term_debt",
  "long_term_debt",
  "current_portion_long_term_debt",
  "long_term_debt_noncurrent",
  "total_current_debt",
  "commercial_paper",
  "earnings_per_share",
  "diluted_earnings_per_share",
  "revenue_growth",
  "net_profit_margin",
  "gross_margin",
  "operating_margin",
  "current_ratio",
  "debt_to_equity_ratio",
  "free_cash_flow",
  "return_on_assets",
  "return_on_equity",
];
export const YEAR = new Date().getFullYear();

export const TODAY = new Date().toISOString().slice(0, 10);
