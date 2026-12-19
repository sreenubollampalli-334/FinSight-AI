# Phases 7 and 8 — Multi-agent research and claim verification

FinSight executes a typed LangGraph workflow for qualitative research, reported financial facts, deterministic calculations, historical trends, company comparisons and mixed research. The original single-agent RAG endpoint remains independent.

## Architecture and conditional routing

The six graph nodes delegate to the existing company-resolution, hybrid-retrieval, financial-tool and LLM modules. The supervisor, research, financial and report agents are deterministic. Qualitative generation and independent evidence-support verification use separate prompts and structured Pydantic responses.

```mermaid
flowchart TD
    Start([START]) --> Supervisor[Supervisor]
    Supervisor -. Valid plan .-> Research[Research]
    Supervisor -. Clarification, unsupported or stopped .-> Report[Report]
    Research -. Document queries .-> Retrieval[Retrieval]
    Research -. Financial tools only .-> Financial[Financial analysis]
    Research -. No work or stopped .-> Report
    Retrieval -. Pending financial tools .-> Financial
    Retrieval -. Evidence ready .-> Verification[Verification]
    Retrieval -. Stopped .-> Report
    Financial -. Pending document queries .-> Retrieval
    Financial -. Results ready .-> Verification
    Financial -. Stopped .-> Report
    Verification -. Additional valid financial input .-> Financial
    Verification -. Targeted evidence retry .-> Retrieval
    Verification -. Verified, exhausted or stopped .-> Report
    Report --> End([END])
```

This follows the compiled graph in `app/workflows/graph.py`, including the conditional edges from the financial and verification nodes. To inspect the programmatically generated Mermaid graph, run from `backend/`:

```powershell
..\.venv\Scripts\python.exe -c "from app.config import get_settings; from app.database.session import SessionLocal; from app.workflows.context import RunContext; from app.workflows.graph import build_graph; print(build_graph(RunContext(get_settings(), SessionLocal)).get_graph().draw_mermaid())"
```

| Agent | Responsibility |
| --- | --- |
| Supervisor | Resolves supported company names and explicit filters, selects a typed research intent, metrics, year range and evidence requirements; requests clarification when necessary |
| Research | Checks local XBRL snapshots, cached SEC filing metadata and indexed filing identities; creates bounded document queries and validated financial-tool tasks |
| Retrieval | Executes existing semantic, keyword or hybrid retrieval with company, fiscal year, filing, section and as-of filters; merges unique passages |
| Financial | Calls registered LangChain financial tools with their Pydantic argument schemas; preserves structured Decimal results, original inputs and source references |
| Verification | Verifies numerical claims and original XBRL inputs deterministically; checks document metadata before asking the qualitative verifier to assess cited excerpts |
| Report | Assembles a structured report from supported claims, original financial results, verified citations and execution statistics |

The workflow supports two companies per job. It pools independent company retrieval requests across at most two threads. Financial tools can operate even if a company has no embedded documents. Missing indexed filings are disclosed rather than automatically ingested. The two-company comparison currently uses the verified Apple and Microsoft XBRL snapshots.

## State and reducers

`ResearchState` is a LangGraph-compatible TypedDict. Its fields are grouped as follows:

- Request and plan: research ID, original and normalized question, filters, intent, companies, fiscal years, structured plan and required metrics.
- Preparation and execution: available filings, XBRL availability, retrieval tasks, attempted query IDs, financial tool tasks and retry selections.
- Evidence: retrieved passages, financial facts, calculated metrics and structured tool outputs.
- Verification: proposed, verified and rejected claims, selected citations, verification verdicts and evidence previously supplied to the drafting model.
- Operational data: retries, model calls, tool calls, execution events, errors, warnings, limitations, status and final report.

Stable identifiers and reducers deduplicate retrieval queries, chunk evidence, tool outputs, financial facts, calculations and verdicts. Verified/rejected claims and citations are assembled by ID during verification. Provider clients, SQLAlchemy sessions and credentials live outside the shared state in a per-execution context. No chat-message history accumulates.

## Tools, verification and retries

The financial agent invokes the existing twelve `StructuredTool` definitions from Phase 6. These include reported metrics, historical trends, comparisons, revenue growth, profit and operating margins, current ratio, debt-to-equity, free cash flow, ROA and ROE. Tool arguments are validated before execution; the deterministic plan identifies exactly which tools are needed. Financial-only requests skip document retrieval and language models.

For financial claims, the verifier resolves the original fact again from XBRL snapshots and trusted filing metadata, checks the exact company, period, unit, currency, accession and filing date, and recomputes calculations or differences from their original input values. Internal comparisons use exact Decimal equality (zero tolerance). Display percentages and ratios use four decimal places; their full-precision values remain in the structured report. Comparisons disclose different fiscal-year ends. Incomplete debt aggregates and missing values remain unavailable.

Qualitative research drafts claims from bounded untrusted excerpts. The deterministic gate rejects unknown evidence IDs, conflicting company or date metadata, untrusted filing URLs, numerical assertions and instruction-like claims. The separate qualitative verifier then assesses whether each claim is supported, partially supported, unsupported, conflicting, or insufficiently supported. A model verdict cannot override a failed deterministic check. Only fully supported claims and their resolved citations appear in the report. Qualitative model assessment is not a guarantee of factual correctness.

When a qualitative claim lacks support, the agent can request a targeted query based on the rejected claim or the uncovered company objective. It deduplicates new passages and preserves supported claims. Financial retries occur only when revalidation resolves a different, valid original fact. Provider authentication, model or quota errors and exhausted budgets are handled without cycling on a permanent failure. When verification cannot establish all requested results, the report retains supported findings and discloses the gap.

## Execution budgets

| Environment setting | Default | Effect |
| --- | ---: | --- |
| MAX_RETRIES | 2 | Shared evidence and financial revalidation retries |
| MAX_MODEL_CALLS | 12 | Total dispatched generation and embedding provider attempts |
| MAX_TOOL_CALLS | 16 | Validated financial tool invocations |
| MAX_RESEARCH_SECONDS | 90 | Research scheduling deadline in seconds |
| MAX_RETRIEVAL_QUERIES | 8 | Document search requests |
| MAX_EVIDENCE_PASSAGES | 18 | Unique retained passages |
| MAX_RESEARCH_CONTEXT_TOKENS | 16000 | Conservative UTF-8 byte-based context envelope including structured schema |
| LLM_MAX_TOKENS | 1800 | Existing configurable per-generation output bound |
| AI_TIMEOUT_SECONDS | 30 | Existing provider request timeout |

Model dispatch is counted separately for LLM and embedding calls. The research workflow disables provider-level automatic retries and uses the shared execution budget for controlled evidence refinement. SEC and provider operations check the research deadline before dispatching new requests. The graph has its own recursion limit. A deadline does not forcibly cancel a blocking operation already in progress; the workflow stops scheduling further operations and reports the verified information it can safely retain.

## Local job persistence and API

The existing research_jobs, reports and research_events tables are used without migrations. The required user foreign key is preserved. Explicitly provision a dedicated inactive, non-login USER-role test account using the local CLI, then set `RESEARCH_DEV_USER_ID` in the private environment. The endpoint validates this exact account and does not accept an arbitrary user ID from requests. Local research endpoints require loopback, `APP_ENV=development` and `AI_ENABLED=true`.

From `backend/`:

```powershell
..\.venv\Scripts\python.exe -m app.research_cli provision-dev-user
$env:RESEARCH_DEV_USER_ID = "<printed-id>"
$env:AI_ENABLED = "true"
..\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --no-access-log
```

The POST request is synchronous. The job is committed before execution and node events are stored with ordered, unique sequences as the workflow runs. Final report, final job status and final event are committed together. The existing database enum maps clarification and insufficient evidence to partial, with the exact terminal status stored in the report and returned by the API.

| Endpoint | Example |
| --- | --- |
| POST /api/research | `{"question":"Compare Apple and Microsoft net profit margin for fiscal year 2026","tickers":["AAPL","MSFT"],"fiscal_year":2026}` |
| GET /api/research/{research_id} | Returns job status, timestamps, event count and report availability |
| GET /api/research/{research_id}/events | Returns sanitized node, timing and budget events in sequence |
| GET /api/reports/{research_id} | Returns structured claims, citations, financial results and verification summary |

Optional filters include `as_of`, `form_type`, `section`, `accession_number`, `period_end`, `metrics`, `retrieval_mode` and `top_k`. Historical trends accept `start_year` and `end_year` instead of a single fiscal year. For example, `{"question":"Apple revenue trend","tickers":["AAPL"],"start_year":2024,"end_year":2026}`. Events contain operational status and counts and omit prompts, credentials and private reasoning.

## Live research verification

The existing free-tier providers and local MySQL were used for bounded tests on December 19, 2026. The reports below are persisted under the configured inactive development owner.

| Research case | Actual status | Model calls | Financial tools | Supported claims | Rejected claims | Report ID |
| --- | --- | ---: | ---: | ---: | ---: | --- |
| Apple business and supply-chain risks | completed | 3 | 0 | 3 | 0 | `869c66fc-4b42-4a87-a427-62ce8a60d04c` |
| Apple business and supply-chain risks, final two-query check | completed | 4 | 0 | 2 | 0 | `20788c9b-8712-423f-be2b-62087128dcc0` |
| Apple revenue growth and net profit margin FY 2026 | completed | 0 | 2 | 2 | 0 | `f6a695be-48ff-474d-9f79-5eaefeb22188` |
| Apple/Microsoft growth, margin and free cash flow FY 2026 | completed | 0 | 1 | 3 | 0 | `9562c3af-2fe1-4227-92b8-edbdf83595c4` |
| Apple financial performance and business risks, first attempt | partial | 3 | 4 | 4 | 2 | `4b936844-1bfd-4cc5-8417-034b38b526f8` |
| Apple financial performance and business risks, after cooldown | completed | 3 | 4 | 6 | 0 | `1dc30b11-f7be-4744-87eb-1ec6919c0572` |
| Apple's exact revenue in 2050 | insufficient_evidence | 0 | 0 | 0 | 0 | `68260cd2-b7ac-4a00-b7a8-461f2c9b8e9f` |

The initial mixed request received a Groq free-tier rate-limit error during qualitative verification. It returned a partial report with four verified financial claims. After the quota cooldown, a single additional request completed with four financial claims and two qualitative claims. The qualitative and mixed completed reports cite [Apple's 2026 10-K](https://www.sec.gov/Archives/edgar/data/320193/000032019326000026/aapl-20260926.htm). The comparative report uses that filing and [Microsoft's 2026 10-K](https://www.sec.gov/Archives/edgar/data/789019/000119312526323660/msft-20260630.htm); it explicitly discloses their September 26 and June 30 period ends.

The final qualitative check executed two distinct retrieval queries, retained eight unique passages and used two embedding and two LLM attempts. Its two claims passed both deterministic checks and the qualitative verifier. The persisted reports were read back from MySQL and their claim/citation references, inactive owner and contiguous event sequences were verified. The latest final execution event exposed the completed status.

| FY 2026 calculation | Apple | Microsoft |
| --- | ---: | ---: |
| Revenue growth | 15.0598% | 17.7887% |
| Net profit margin | 27.6035% | 40.3054% |
| Free cash flow | $136.056B | $66.987B |

Unsupported-claim evidence retries and financial revalidation retries are verified with mocked providers to avoid spending live quota. No new filing documents were embedded for these research tests.

## Testing and limitations

```powershell
cd backend
..\.venv\Scripts\python.exe -m pytest -q
$env:RUN_MYSQL_INTEGRATION = "1"
..\.venv\Scripts\python.exe -m pytest -q -rs
Remove-Item Env:RUN_MYSQL_INTEGRATION
```

The automated tests use fake LLM and retrieval providers, local XBRL fixtures and disposable database state. The existing MySQL integration tests are read-only. The research workflow does not provide durable restart recovery. Live providers can rate-limit calls; the completed or partial report describes their effect. Microsoft qualitative filing documents are not indexed, so comparative qualitative coverage is limited. Advanced authentication and production job scheduling remain outside this phase.

Final regression result: **109 passed, 0 failed, 0 skipped**, including both live read-only MySQL integration tests. The existing Windows Chroma compatibility engine emitted its legacy configuration deprecation warnings.

## Phase acceptance checklist

- [x] Typed shared state, compiled LangGraph nodes and explicit conditional routing.
- [x] Company/period planning, parallel company retrieval, bounded evidence and stable deduplication.
- [x] Existing financial tools integrated with deterministic, typed invocation.
- [x] Exact Decimal, source, period and citation verification plus independent qualitative verification.
- [x] Targeted evidence retries, valid-input financial retry, model/tool/timeout/recursion bounds, and partial reports.
- [x] MySQL job/report/event persistence using the explicitly configured inactive owner.
- [x] Four loopback-only research and report API endpoints; single-agent RAG regression preserved.
- [x] Five requested live research scenarios verified, including recovery from a free-tier rate limit; retry behavior verified with fixtures.
- [x] Full regression suite, current Mermaid graph, configuration and usage documentation.
