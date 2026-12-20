# Phase 11 – Professional React frontend and API integration

## Architecture

The Vite application uses React 19 and TypeScript with Tailwind CSS utilities, a shared custom design system, React Router, TanStack Query, Axios, and a fetch-based SSE stream. React Hook Form and Zod validate registration and login. Recharts displays backend financial values, Lucide supplies icons, and React Markdown renders report summaries with raw HTML disabled.

The app uses a dark financial workspace by default and a persistent light-theme preference. It has a collapsible desktop navigation, mobile drawer, breadcrumbs, an authenticated profile menu, responsive cards and tables, loading skeletons, empty states, status labels, notifications and confirmation dialogs.

```text
frontend/src/
  api/             centralized Axios client and typed API operations
  components/      common controls, financial charts and facts, reports, timeline, toast
  context/         session and theme providers
  hooks/           authentication and authenticated SSE consumption
  layouts/         responsive protected workspace
  pages/           landing, authentication, dashboard, research, company, comparison,
                   history, saved reports, report details, settings and admin
  routes/          protected, admin and public routing
  types.ts         actual response and request contracts
  utils.ts         financial and date formatting, SEC link validation
  tests/           mocked frontend tests
```

Dependency versions are recorded in package.json and package-lock.json. TypeScript was moved from the initial 7.x build to the 6.0 release compatible with typescript-eslint. Vitest, React Testing Library, jsdom, ESLint, Prettier and Playwright support local development and validation.

## Routes

| Path | Function |
| --- | --- |
| / | Product landing |
| /login, /register | Authentication |
| /dashboard | Real research counts, company coverage, revenue chart and recent activity |
| /research, /research/:conversationId | Research workspace with saved conversations, filters, follow-ups, progress and cancellation |
| /companies, /companies/:ticker | Company explorer, metrics, ratios, historical financial charts and SEC filings |
| /compare | Company comparison and backend-calculated differences |
| /history | Paginated, searchable research history |
| /saved-reports | Bookmarked reports |
| /reports/:researchId | Persisted report, citations, print/PDF via browser, feedback and bookmark |
| /settings | Read-only account profile, theme and sign-out |
| /admin | Administrator-only filing discovery, individual ingestion, job status and vector indexing |
| /404 and unmatched paths | Not found |

## Authentication

Access tokens are held only in JavaScript memory. Registration returns the backend-created user and directs them to sign in. Login and refresh use credentialed Axios requests with the backend's HttpOnly refresh cookie. The non-secret signed CSRF value comes from the returned session or finsight_csrf cookie, and is passed in X-CSRF-Token on refresh/logout. The same-site local frontend/backend host must be consistent (localhost in this setup). The backend explicitly permits the frontend origin http://localhost:5173.

An Axios interceptor attaches the bearer token. HTTP 401 responses share an in-flight refresh promise and retry once; authentication endpoints use a separate client. Session generation checks prevent old user requests from replaying after a session change. On logout or loss of authentication, the user-specific Query cache is cleared and protected research components unmount. Protected pages use the current session and ADMIN routes additionally check the backend-provided role. The backend continues to enforce ownership and permissions.

## Research and report integration

The research UI submits the implemented ResearchRequest schema. Company, FY, form, date, section, accession and retrieval filters are optional. When filters are omitted on a follow-up, the backend resolves conversation context. A conversation holds one active job as enforced by the backend. Each request receives an actual research ID; status polling and authenticated SSE report the lifecycle.

The SSE hook uses AbortController, incremental UTF-8 decoding, multiline data parsing and persisted numeric IDs. It skips replayed IDs, reconnects at most four times, refreshes the access token on 401, and uses persisted status/events while streaming is unavailable. Heartbeats do not advance the cursor. Terminal jobs trigger persisted report retrieval. Timeline states are derived from the actual operational events for the six backend agents. Unexecuted agents are shown as skipped after a terminal outcome. The UI does not show private reasoning or estimated percentages.

Cancellation uses the authenticated cancel endpoint, with acknowledgement that blocking operations may finish before the next cooperative cancellation boundary. Successful and partial reports show grounded facts, calculations, source citations, claims, verification, reporting periods, warnings, limitations and execution counts. Missing data remains unavailable. Browser printing is supported from the dedicated report page. SEC source links must use HTTPS and a sec.gov hostname. XBRL and qualitative citations are distinguished using backend metadata.

## Financial explorer and comparison

The frontend reads actual company metadata, discovered SEC filings, locally ingested documents, reported financial metrics, calculated ratios and historical trends. Revenue, net income, operating cash flow and net profit margin are rendered from backend responses. Missing years are not converted to zero, and trend charts do not connect missing points. Comparison cards and tables use the backend's values, units, differences and period alignment. Charts use independent scales for separate metrics and include source evidence and tabular summaries. Formulas and original inputs are inspectable. Company and year selection never triggers ingestion or indexing.

The admin console uses backend role-checked routes, only ingests a selected discovered filing, polls the returned job ID, and can index a selected completed local document following explicit confirmation. Provider/collection statistics are read only. No quota-consuming admin operation was executed during Phase 11 verification.

## Local configuration and commands

The frontend exposes only VITE_API_BASE_URL. Copy frontend/.env.example to frontend/.env.local if a different base is required. Do not put provider credentials in frontend environment variables. Backend AI_ENABLED must be true for financial/research operations. Use the existing valid JWT secret and configured MySQL. INGESTION_ENABLED is required for the backend's local administrator ingestion feature.

From the repository root, in one terminal:

```powershell
cd backend
..\.venv\Scripts\python.exe -m alembic upgrade head
..\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

In another terminal:

```powershell
cd frontend
npm ci
npm run dev -- --host localhost --port 5173
```

Open http://localhost:5173, register an account, and sign in. The administrator provisioning command remains the interactive backend CLI.

For a port conflict, use port 8001 for the backend and set VITE_API_BASE_URL=http://localhost:8001 in the frontend process before launching Vite. Keep the allowed origin on port 5173. Phase 11 verification used 8001 because port 8000 was already occupied by another process.

## Tests and build

```powershell
cd frontend
npm run typecheck
npm run lint
npm run test
npm run build
```

The browser integration script uses Playwright with an installed Chrome browser and the real MySQL-backed API. It creates local test accounts and research records, uses deterministic financial queries, takes actual screenshots, and checks authorization. Start the backend and frontend first, then:

```powershell
cd frontend
$env:FINSIGHT_WEB_URL = "http://localhost:5173"
$env:FINSIGHT_API_URL = "http://localhost:8000"
npm run test:live
```

Backend regression (from backend):

```powershell
$env:RUN_MYSQL_INTEGRATION = "1"
..\.venv\Scripts\python.exe -m pytest -q
```

## Minimal backend changes

ResearchJobResponse now includes the authenticated owner's saved bookmark flag. The existing GET /api/research/{id} returns this flag even if the report is old or outside the conversation's first history page. The existing history rows now include report_available. No new routes, dependencies, database tables or migrations were required. The fields are additive and preserve existing API behavior and resource ownership.

## Screenshots

Actual Chrome screenshots captured against local frontend and backend:

- [Public landing](phase-11-screenshots/landing.png)
- [Dark dashboard](phase-11-screenshots/dashboard.png)
- [Light dashboard](phase-11-screenshots/dashboard-light.png)
- [375px dashboard](phase-11-screenshots/dashboard-375.png)
- [768px dashboard](phase-11-screenshots/dashboard-768.png)
- [Research report and agent timeline](phase-11-screenshots/research-report.png)
- [Company comparison](phase-11-screenshots/comparison.png)

## Limitations

The local MVP uses existing in-process research execution and the backend's existing single-process concurrency and timeout boundaries. SEC/XBRL availability, filing discovery and provider limits can vary. Client-side route role checks complement backend permissions. Browser cookie restoration requires a same-site configuration and the permitted CORS origin. The local app is intended for financial research and education; it does not provide stock market quotes or investment recommendations. Live qualitative provider testing and quota-consuming ingestion/indexing were omitted to preserve the user's free-tier quota.

## Phase 11 acceptance report

Final verification on December 20, 2026 used Chrome against the production Vite preview and the actual local MySQL-backed FastAPI service. The frontend ran at http://localhost:5173 with the backend on http://localhost:8001 for isolation.

| Check | Result |
|---|---|
| TypeScript type checking | Passed |
| ESLint and existing Oxlint command | Passed, zero errors; five non-blocking React development lint warnings (Fast Refresh mixed exports and one form-reset effect) |
| Frontend automated tests | 20 passed across 5 files, 0 failed, 0 skipped |
| Production build | Passed; route-level lazy loading and Recharts separated into chunks |
| Backend regression and real MySQL schema verification | 117 passed, 0 failed, 0 skipped; existing ChromaDB deprecation warnings |
| Live browser smoke test | Completed successfully with all seven requested workflows |
| Responsive layout | 375px, 768px and 1440px dashboard; 375px research report; 768px comparison; no page overflow once resize settled |
| Accessibility and themes | Keyboard-opened mobile menu and Escape dismissal; dark/light toggle, labelled forms and visible focus styles |
| Provider use | The two live research reports each reported zero model calls; no paid AI requests or indexing operations |

### Live workflow outcomes

1. Registration, login, protected dashboard access and refresh-cookie session restoration passed.
2. An Apple FY2026 revenue request returned HTTP 202, connected to authenticated SSE, rendered persisted operational agent events and a verified report with an SEC source citation.
3. The follow-up about net profit margin resolved Apple and FY2026 through the same conversation and completed.
4. Apple–Microsoft comparison returned actual backend financial data and rendered financial charts, differences and source citations. The Apple details page also displayed its historical financial views.
5. The history page exposed the completed report, its bookmark was reflected in Saved Reports, and feedback was persisted.
6. An unauthenticated visitor was redirected to login; a regular user was redirected away from Admin Console and rejected by its API; a second account was denied access to the first account's report.
7. Logout redirected to login and protected data was no longer displayed. The browser reported no runtime exceptions.

### Acceptance checklist

- [x] Requested React/TypeScript/Vite/Tailwind technology stack and modular frontend architecture.
- [x] Professional public landing, authentication screens, responsive workspace and themes.
- [x] Authenticated API client, single-flight refresh, protected routes and owner-specific query cache.
- [x] Real dashboard, conversation management, research submission, authenticated SSE, operational agent timeline and cancellation controls.
- [x] Persisted structured reporting, SEC/XBRL sources, financial metrics, ratios, trends and company comparison.
- [x] Research history, bookmarks, report detail, feedback and read-only account settings.
- [x] Administrator-only interface with confirmed individual operations; mocked administrator success and real regular-user denial verified.
- [x] Consistent loading, error, empty and missing-data states; validated external links and safe report Markdown.
- [x] Frontend configuration, final documentation, actual browser screenshots, test/build commands and regression checks.
- [x] Existing backend behavior preserved with only additive report-availability and bookmark fields. No migration, deployment, credential exposure or billable provider activity.

Additional actual screenshots:

- [Company financial details](phase-11-screenshots/company-details.png)
- [375px research report](phase-11-screenshots/research-mobile.png)
