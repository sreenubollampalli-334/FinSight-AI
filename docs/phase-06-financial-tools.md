# Phase 6 — Deterministic XBRL financial tools

## XBRL sources and fact selection

The existing SEC client saves dated company-facts snapshots under `storage/facts/{cik}/` and submission metadata in the local cache. The financial service reuses these files, loads original numbers with Decimal-aware JSON parsing, and uses the recorded MySQL filing metadata when applicable. Missing snapshots and necessary updates use the existing SEC request limits, User-Agent, timeouts and retry behavior. No additional database tables are needed.

The source parser supports the US GAAP taxonomy and the relevant DEI fiscal year, fiscal period and reporting-date focus metadata when supplied. It verifies the CIK, accession, form, filing date and reporting period against official submissions. The fiscal year in a comparative XBRL row belongs to the filing that reports the value, so the resolver also establishes the actual target fiscal-period start and end through current-period duration facts. Annual durations of 350–380 days and standalone quarterly durations of 70–110 days are supported. Instant balance-sheet values must match the period end, and duration facts must match both start and end.

For a given target period, the newest compatible source filed on or before the optional as-of date wins, with amended filings preferred for equal filing dates. Identical duplicates are collapsed; differing values or currencies in equally recent evidence for the selected tag produce an ambiguous result. The selected taxonomy, tag, source filing's fiscal-year label and actual target fiscal period are retained. No calendar-year inference, imputation of zero or unrestricted currency conversion is performed.

The source data comes from the [SEC company facts and submissions APIs](https://www.sec.gov/search-filings/edgar-application-programming-interfaces). Recent submission metadata limits the available historical periods. An as-of cutoff excludes future filing dates, but a current SEC snapshot alone cannot recreate historical extraction corrections whose filing timestamps did not change.

## Financial metric registry

| Metric | Primary US GAAP tag |
| --- | --- |
| revenue | RevenueFromContractWithCustomerExcludingAssessedTax |
| net_income | NetIncomeLoss |
| gross_profit | GrossProfit |
| operating_income | OperatingIncomeLoss |
| total_assets | Assets |
| total_liabilities | Liabilities |
| current_assets | AssetsCurrent |
| current_liabilities | LiabilitiesCurrent |
| stockholders_equity | StockholdersEquity |
| cash_and_cash_equivalents | CashAndCashEquivalentsAtCarryingValue |
| operating_cash_flow | NetCashProvidedByUsedInOperatingActivities |
| capital_expenditure | PaymentsToAcquirePropertyPlantAndEquipment |
| short_term_debt | ShortTermBorrowings |
| long_term_debt | LongTermDebt |
| current_portion_long_term_debt | LongTermDebtCurrent |
| long_term_debt_noncurrent | LongTermDebtNoncurrent |
| total_current_debt | DebtCurrent |
| commercial_paper | CommercialPaper |
| earnings_per_share | EarningsPerShareBasic |
| diluted_earnings_per_share | EarningsPerShareDiluted |

Revenue alternatives include Revenues and SalesRevenueNet. Short-term borrowing alternatives are separately registered. Commercial paper and the current and noncurrent portions of long-term debt are distinct accounting concepts. Basic and diluted EPS are also distinct. Alternative tags retain their original identities; monetary facts use currency units and EPS uses currency per share.

## Deterministic calculations

The calculation layer uses Decimal with 50 significant digits for division. Full calculated Decimal values serialize as JSON strings; displayed RAG ratios are rounded to four decimal places. Every result includes original fact inputs, filing citations, formula, reporting period, warnings and calculation status.

| Metric | Formula |
| --- | --- |
| Revenue growth | (current revenue − previous revenue) / previous revenue × 100 |
| Net profit margin | net income / revenue × 100 |
| Gross margin | gross profit / revenue × 100 |
| Operating margin | operating income / revenue × 100 |
| Current ratio | current assets / current liabilities |
| Debt-to-equity ratio | verified non-overlapping interest-bearing debt / stockholders' equity |
| Free cash flow | operating cash flow − absolute capital expenditure outflow |
| Return on assets | net income / ((beginning assets + ending assets) / 2) × 100 |
| Return on equity | net income / ((beginning equity + ending equity) / 2) × 100 |

Inputs must have matching company, currency, units and required actual reporting dates. Prior-year beginning balances must be adjacent to the current period. Missing balances prevent calculation. Zero denominators cause invalid input status, while negative denominators or equity carry economic-interpretation warnings. Negative reported capital expenditure is normalized to its outflow magnitude.

Debt aggregation selects a verified total current debt and noncurrent long-term debt pair, or short-term borrowing plus total long-term debt, or short-term borrowing with current and noncurrent long-term components. Multiple overlapping concepts are never summed together. All components of an aggregate must come from the same filing. Commercial paper does not establish total short-term borrowing, and liabilities do not establish interest-bearing debt.

## LangChain and RAG

The `build_financial_tools()` function in `app.tools.financial_tools` exposes 12 structured LangChain tools:

- `get_financial_metric`, `compare_companies`, `get_financial_trend`
- `calculate_revenue_growth`, `calculate_net_profit_margin`, `calculate_gross_margin`, `calculate_operating_margin`
- `calculate_current_ratio`, `calculate_debt_to_equity`, `calculate_free_cash_flow`
- `calculate_return_on_assets`, `calculate_return_on_equity`

Each accepts typed inputs and returns JSON-serializable results. The numerical RAG route identifies supported numerical requests and resolves them deterministically, returning values in `financial_evidence` with filing citations and a null model identifier. Text-based questions still use the existing retrieval and Groq pipeline. Questions requiring an unspecified company or fiscal year return clarification. Missing numerical values are never filled in by the model.

## Financial API

Keep the development backend bound to loopback and enable `AI_ENABLED=true` in the existing environment.

| Method and endpoint | Example parameters |
| --- | --- |
| GET /api/financial/AAPL/metrics | `?fiscal_year=2026&metric=revenue&metric=net_income` |
| GET /api/financial/AAPL/ratios | `?fiscal_year=2026` |
| GET /api/financial/AAPL/trends | `?metric=revenue&start_year=2024&end_year=2026` |
| POST /api/financial/compare | `{"tickers":["AAPL","MSFT"],"fiscal_year":2026,"metrics":["revenue","net_profit_margin","free_cash_flow"]}` |
| POST /api/rag/query | `{"ticker":"AAPL","fiscal_year":2026,"question":"Calculate Apple's net profit margin"}` |

The metrics endpoint accepts FY, Q1, Q2 or Q3, with FY as the default. Calculations/comparison/trends use annual facts. The optional `as_of` date applies to filing availability. Comparisons return each company's own fiscal reporting dates and first-company minus second-company differences only for compatible results. Percentage differences are expressed in percentage points. Different fiscal-year ends are explicitly disclosed.

## Live FY 2026 verification

The implementation processed the original Apple XBRL snapshot and retrieved the Microsoft company-facts and submissions snapshots without indexing any new documents. The official 2026 filings were [Apple's 10-K](https://www.sec.gov/Archives/edgar/data/320193/000032019326000026/aapl-20260926.htm) and [Microsoft's 10-K](https://www.sec.gov/Archives/edgar/data/789019/000119312526323660/msft-20260630.htm), which end on September 26 and June 30, respectively.

Selected Apple values were independently extracted from the locally stored original SEC inline-XBRL filing, applying the reported fact context, sign and scale. These calculations from the independently extracted inputs exactly matched the service results at the configured Decimal precision.

| Calculation | Original inputs (USD billions) | Result (display) |
| --- | --- | ---: |
| Revenue growth | (478.834 − 416.161) / 416.161 × 100 | 15.0598% |
| Net profit margin | 132.175 / 478.834 × 100 | 27.6035% |
| Gross margin | 233.602 / 478.834 × 100 | 48.7856% |
| Operating margin | 158.063 / 478.834 × 100 | 33.0100% |
| Current ratio | 173.857 / 169.915 | 1.0232 |
| Free cash flow | 145.097 − 9.041 | $136.056B |

Additional Apple results were ROA 34.6103% and ROE 142.2567%, using verified beginning/ending balances. The service returned insufficient data for debt-to-equity because the snapshot did not establish the full short-term/current borrowing aggregate. It retained Apple's separately disclosed $1.997B commercial paper and $78.114B long-term debt without assuming these exhaust every required debt concept.

| FY 2026 metric | Apple | Microsoft |
| --- | ---: | ---: |
| Revenue | $478.834B | $331.839B |
| Revenue growth | 15.06% | 17.79% |
| Net income | $132.175B | $133.749B |
| Net profit margin | 27.60% | 40.31% |
| Gross margin | 48.79% | 67.94% |
| Operating margin | 33.01% | 46.78% |
| Current ratio | 1.0232 | 1.2303 |
| Debt-to-equity | Insufficient data | Insufficient data |
| Free cash flow | $136.056B | $66.987B |

These are each company's fiscal-year results rather than synchronized calendar periods. Historical Apple revenues for 2024, 2025 and 2026 resolved to $391.035B, $416.161B and $478.834B, respectively, with adjacent year-over-year growth computed from the verified annual dates.

## Automated testing

```powershell
cd backend
..\.venv\Scripts\python.exe -m pytest -q
$env:RUN_MYSQL_INTEGRATION = "1"
..\.venv\Scripts\python.exe -m pytest -q
Remove-Item Env:RUN_MYSQL_INTEGRATION
```

Financial unit tests use local synthetic XBRL and submission fixtures, deterministic calculation assertions, the LangChain tool schemas and API validation. The numerical RAG test verifies that no retrieval/LLM invocation is needed. The live MySQL integration tests are read-only.

The final regression suite returned **92 passed, 0 failed, 0 skipped**, including the two read-only MySQL checks. Chroma's existing Windows compatibility engine emitted its legacy configuration deprecation warnings.

All four live financial endpoints returned HTTP 200. The numerical RAG request for Apple's FY 2026 net profit margin and free cash flow returned the verified Decimal values and filing citations with a null generation model identifier. Backend readiness also returned HTTP 200. No AI inference calls or new document embeddings were made during financial verification.
