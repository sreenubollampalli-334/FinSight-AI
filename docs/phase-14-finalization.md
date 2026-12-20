# Phase 14 — Security, optimization and final MVP report

## Status at December 20, 2026

The local application was exercised against actual MySQL, SEC facts, persistent Chroma and free-tier AI providers. Phase 13's evaluation framework and Phase 14's code, CI configuration and documentation are implemented. The scope is a locally runnable MVP. Live Microsoft qualitative generation reached the Groq rate limit, one Apple live dataset case requires independent manual review, and unresolved dependency advisories remain. Phase 12, cloud deployment and broader document ingestion are deferred.

## Implemented changes

| Area | Files |
| --- | --- |
| Evaluation dataset, independent expected values, fixtures, scoring, offline/live runner, benchmark, coverage and results | `evaluation/datasets/`, `evaluation/fixtures.py`, `evaluation/evaluators.py`, `evaluation/run_evaluation.py`, `evaluation/benchmark.py`, `evaluation/coverage.py`, `evaluation/edge_cases.py`, `evaluation/results/`, `evaluation/README.md` |
| Security hardening | `backend/app/auth/service.py`, `backend/app/core/logging.py`, `backend/app/api/routes/research.py`, `frontend/src/api/client.ts`, `.gitignore` |
| Keyword corpus reuse | `backend/app/rag/hybrid_search.py`, `backend/app/workflows/context.py` |
| Backend regression coverage | `backend/tests/test_auth.py`, `backend/tests/test_rag_pipeline.py` |
| Frontend lint and regressions | `frontend/src/context/`, `frontend/src/hooks/`, `frontend/src/components/Timeline.tsx`, `frontend/src/components/agent-state.ts`, `frontend/src/layouts/DashboardLayout.tsx`, `frontend/src/pages/`, `frontend/src/tests/` |
| Browser integration | `frontend/live-phase11.mjs`, `frontend/live-admin-phase13.mjs`, `docs/phase-13-screenshots/` |
| CI and documentation | `.github/workflows/ci.yml`, `README.md`, `docs/architecture.md`, `docs/phase-13-ai-evaluation.md`, this report |

The existing production architecture and previously applied database migrations are preserved. Microsoft FY2026 10-K was ingested and indexed using existing ingestion and embedding infrastructure.

## Application and AI security audit

| Finding or review | Severity | Action and verification | Remaining limitation |
| --- | --- | --- | --- |
| Malformed Unicode CSRF input could cause comparison errors | Low | Require fixed-length ASCII hexadecimal values before constant-time comparison. New valid and malformed token regressions passed. | HTTPS and secure-cookie configuration are required outside local HTTP development. |
| Bearer token could be sent by an absolute URL or mutated request base | Medium | Restrict the frontend Axios interceptor to relative API paths and the configured origin. Added regression covering forbidden URL variants. | The local application origin must be trusted; XSS would still be material. |
| Missing browser hardening and sensitive-response cache policy | Low | Add no-sniff, frame denial, referrer policy and API no-store defaults; SSE explicitly no-store. Auth error header regression passed. | Full deployment CSP, TLS and reverse-proxy hardening remain future work. |
| JWT, passwords, refresh tokens and CSRF | Reviewed | Existing token claim validation, password hashing, rotation, hashed refresh token persistence, cookie and CSRF checks, bounded authentication throttling. Backend and live refresh tests passed. | Rate limiting is per process; deployment-wide throttling is deferred. |
| Resource ownership and admin access | Reviewed | Owner-scoped query endpoints and backend role checks were inspected; two-user research, report, conversation and SSE isolation, normal-user admin denial and positive admin console access passed in a real browser. | Additional adversarial testing is pending. |
| Injection, traversal, SSRF and errors | Reviewed | SQLAlchemy bound queries, validated request models, fixed SEC client hosts and controlled storage paths; safe exception mappings, text rendering, request-size bounds and local CORS policy inspected. | This was a code and regression audit. A broader penetration test is pending. |
| AI prompt injection, tools, citation bypass | Reviewed | Existing structured model output, allowed financial metrics and company identifiers, evidence metadata constraints, bounded context/requests/retries and verification-before-reporting were exercised against adversarial fixtures. No model-controlled SQL, shell, arbitrary file or administrative execution tool is exposed. Failed verification rejects claims; the Groq-limited case had zero verified claims. | Model-based qualitative verification can still err. External independent evidence assessment remains needed. |
| Secret management | Reviewed | Eight Git revisions scanned for high-confidence Groq, Google, JWT and private-key patterns; no matching candidate files. Runtime directories, environment files, frontend build, checkpoints and temporary outputs are ignored. | Pattern-based scanning has finite coverage. Keep private values in local environment files and avoid logs/screenshots containing credentials. |

Security guidance consulted: [OWASP REST Security](https://cheatsheetseries.owasp.org/cheatsheets/REST_Security_Cheat_Sheet.html), [OWASP CSRF Prevention](https://cheatsheetseries.owasp.org/cheatsheets/Cross-Site_Request_Forgery_Prevention_Cheat_Sheet.html), [SEC EDGAR access guidelines](https://www.sec.gov/search-filings/edgar-search-assistance/accessing-edgar-data).

### Dependency audit

- `npm audit` reported zero vulnerabilities. `python -m pip check` reported no broken requirements.
- `pip-audit --local --format json` reported nine advisory records, eight distinct IDs, in ChromaDB 1.5.9 and orjson 3.13.0. The tool returned no fixed versions for these records. [Actual audit JSON](../evaluation/results/python-dependency-audit.json).
- ChromaDB: PYSEC-2026-311, PYSEC-2026-3814, PYSEC-2026-3815 and PYSEC-2026-3813. These involve server endpoints, model repositories or tenant access. FinSight uses an in-process persistent client without exposing a standalone Chroma server or accepting user-configured models. The package still requires patched releases when available.
- orjson: PYSEC-2026-4404, PYSEC-2026-4405, PYSEC-2026-4403 and PYSEC-2026-4406. These cover parser memory-safety and collision behavior in the transitive dependency. Exposure depends on input and code path; the advisory remains unresolved.
- The installed dependency set passes the regression suites. Chroma emits existing deprecation warnings. No forced upgrades or changes to the checked-in lockfiles were necessary. Dependency usage was reviewed at the application level; no package removal was justified by the available evidence.

## Performance review

The production workflow now reuses the revision-aware BM25 corpus shared by the existing AI service. An isolated 36-record benchmark over twenty repeats measured a cold median of 28.072 ms and shared median of 20.405 ms, a 27.3% reduction with equivalent rankings. These timings describe the synthetic keyword workload only. [Benchmark evidence](../evaluation/results/cache-benchmark.json).

Indexing reuse was checked against MSFT: all 245 existing chunks were skipped, zero inserted, zero updated and zero failed. The active persistent collection has 413 unique chunk IDs with valid ticker, fiscal year and accession metadata. Deterministic research avoids paid-model generation. Conversation history, model and tool calls, retrieval queries, evidence and execution deadlines remain bounded. Existing route-level lazy loading and query caching were inspected. Production Vite output includes a 499.91 kB main JS chunk and 462.53 kB financial chunk before compression; code splitting is present, and bundle performance remains a future measurement area. No application-wide speedup is claimed.

## MySQL and local persistence

Completed and verified. Migration `0003_research_auth` is current. Actual schema inspection reported 12 foreign keys, unique `(research_id, sequence)` events, `(user_id, report_id)` saved reports and refresh-token hash, plus feedback indexes on research ID and user/date. Existing UTC timestamp and terminal transition logic was reviewed. The `/ready` endpoint returned `{"status":"ready"}` and `/health` returned `{"status":"healthy"}`. [Coverage/schema evidence](../evaluation/results/coverage.json).

Use the existing local database or create an isolated new schema with a dedicated MySQL account and required schema privileges as documented in the [README](../README.md). From `backend/`:

```powershell
..\.venv\Scripts\python.exe -m alembic heads
..\.venv\Scripts\python.exe -m alembic current
..\.venv\Scripts\python.exe -m alembic upgrade head
..\.venv\Scripts\python.exe -m alembic check
```

For operator-managed backups, choose a protected path and use MySQL's password prompt. Stop local services before copying persistent storage, including Chroma and checkpoints, to preserve a consistent snapshot. Keep backup files outside Git.

```powershell
mysqldump --single-transaction -u finsight_app -p --result-file=C:\Backups\finsight.sql finsight_ai
```

To validate recovery, create a separate empty test schema with appropriate permissions using MySQL administration. Restore into that isolated schema with `mysql -u <restore-user> -p <test-schema>` and run `SOURCE C:/Backups/finsight.sql;` inside the MySQL client. Verify migrations, counts and application readiness using a separate local configuration pointing to the test schema and copied storage. A backup/restore drill was deferred to preserve application data.

## Automated and live integration verification

| Check | Result |
| --- | --- |
| Backend pytest, including local MySQL integration | 122 passed, zero failures or skips |
| Frontend Vitest | 21 passed, zero failures or skips |
| Total regression tests | 143 passed |
| TypeScript and ESLint | Passed, zero lint warnings |
| Vite production build | Passed, 9.17 seconds |
| GitHub Actions | Configured and YAML parsed; remote execution pending |

An initial frontend interceptor test failure was corrected by preserving mock registration between tests. Its final rerun passed. The offline fixture smoke initially encountered Windows temporary vector cleanup, which was corrected to use an isolated temporary directory; final run passed. Local read-only coverage initially lacked socket access in the restricted environment and passed when granted loopback access.

Chrome Playwright ran against actual production-preview React and FastAPI on local ports 5173 and 8001. All scripted assertions passed.

| Workflow | Actual result |
| --- | --- |
| A Authentication | Registration, login, dashboard, refresh, logout and protected navigation passed. |
| B Numerical research | Apple revenue USD 478,834,000,000; persisted research, finance path, SSE, timeline, report and citations passed. |
| C Memory | Follow-up inherited Apple and FY2026, selected margin and respected explicit MSFT filter. |
| D Comparison | Apple/Microsoft revenue, growth, margin, free cash flow, chart, table and differing fiscal dates checked. |
| E Qualitative | Apple report completed with two claims, two validated citations, six retrieved passages, two LLM calls and one embedding call in 17.547 seconds. Both claims were manually supported by their cited excerpts. The separate MSFT limited live evaluation returned `GROQ_RATE_LIMIT`. |
| F Lifecycle | Queued acceptance, progress/terminal state, ordered persisted SSE replay and cooperative cancellation (`cancelled`) passed. |
| G History | History, saved report, feedback submission/update, bookmark removal and conversation restoration passed. |
| H Authorization | Unauthenticated rejection, two-user research/report/conversation/SSE isolation and normal-user admin denial passed. |
| I Errors | Missing fiscal data, invalid request and cancelled research passed in live API/browser. Provider and insufficient-evidence, failed/partial report paths are covered by controlled tests or evaluation. A controlled connection refusal on the actual admin status request rendered the error state and recovered on retry. |
| J Responsive | 375, 768 and 1440px dashboard and authorized admin console, theme toggle and mobile research screenshot passed. |

Actual screenshots are in [Phase 13 screenshots](phase-13-screenshots/). Browser-generated test users and their test research remain in the local database. The dedicated admin QA account was deactivated and demoted at test completion. No existing user data was deleted.

## Company coverage and evaluation

| Company | FY2025 checked metrics | FY2026 checked metrics | Annual filing indexed | Chunks |
| --- | --- | --- | --- | ---: |
| AAPL | Available | Available | 2026 | 168 |
| MSFT | Available | Available | 2026 | 245 |
| NVDA | Available | Available | Deferred | 0 |
| AMZN | Available | Insufficient annual data | Deferred | 0 |
| GOOGL | Available | Insufficient annual data | Deferred | 0 |

Checked metrics are revenue, net income and total assets. All five have cached companyfacts and recent filing metadata. The evaluation attempted all 100 cases, with 98 passed, one quota-blocked and one requiring manual review. 111/111 numeric assertions passed across both modes, and eight supplementary edge cases passed. The [Phase 13 report](phase-13-ai-evaluation.md) covers retrieval, citation, task completion, baseline, calls, latency, ground truth and raw result evidence.

## Reproduce locally

Use the existing private `backend/.env` and virtual environment. The [README](../README.md) contains initial installation, MySQL setup, environment variables, migrations, SEC ingestion, indexing, API examples and startup.

Terminal 1 from repository root:

```powershell
cd backend
..\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --no-access-log
```

Terminal 2 from repository root:

```powershell
cd frontend
npm ci
npm run dev -- --host localhost --port 5173
```

For full automated tests, run from `backend/`:

```powershell
$env:RUN_MYSQL_INTEGRATION = '1'
..\.venv\Scripts\python.exe -m pytest -q
```

From `frontend/`:

```powershell
npm run typecheck
npm run lint
npm run test
npm run build
```

To run the extended browser suite when the application is running, use `FINSIGHT_API_URL` for the actual backend port and set `FINSIGHT_PHASE13=1`. The optional `FINSIGHT_PHASE13_QUALITATIVE=1` flag invokes a real provider; set it only within free-tier quota. Then execute `npm run test:live` from `frontend/`. The read-only admin browser test can be run with `node live-admin-phase13.mjs` from `frontend/`. It creates, then demotes and disables, one unique test administrator. Evaluation commands and budgets are in [evaluation README](../evaluation/README.md).

## Final acceptance checklist

- **Completed and verified:** backend health/readiness, MySQL schema, registration/login/refresh, ownership and administrator authorization, research persistence, conversation memory, SSE replay, cancellation, history, saved reports, feedback, numerical and qualitative Apple browser workflows, comparison, responsive dashboard/admin console, browser connection-failure recovery, production build, 100-case evaluation, financial and retrieval metrics, security review, secret scan, dependency audit, lint/typecheck, documentation and measured benchmark.
- **Implemented but not live-verified:** CI remote run, independent review of every standalone live qualitative claim, complete evidence labeling and a full server-shutdown outage drill.
- **Blocked by provider quota:** Microsoft qualitative evaluation. Its document ingestion and index completed successfully.
- **Deferred:** indexing additional companies, wider independently reviewed qualitative dataset, backup/restore drill in an isolated schema, patched dependency releases, deployment hardening and Phase 12 cloud work.
- **Not applicable:** Docker, AWS and cloud deployment acceptance.

This report and the raw measurements are working-tree artifacts. No changes were committed or pushed, no actual environment secrets were overwritten, and no old migration was edited.
