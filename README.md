# FinSight AI

FinSight AI is a locally runnable full-stack financial research assistant. It combines source-linked SEC filings, deterministic financial analysis and six-agent LangGraph research in a React dashboard. Financial research usually requires navigating long filings, reconciling comparable periods and tracing calculations to their source. FinSight brings those tasks into one research workspace with explicit evidence and missing-data handling.

## Product overview

- Research companies and ask follow-up questions in persisted conversations.
- Explore SEC annual and quarterly filing metadata, XBRL facts, ratios, historical trends and two-company comparisons.
- Find filing passages through Gemini semantic search, BM25 keyword ranking and reciprocal rank fusion (RRF).
- Use deterministic Decimal calculations and independently verified qualitative claims from Groq.
- Inspect source-linked reports, live agent progress, saved research, feedback and authenticated administration.

![FinSight research dashboard](docs/phase-13-screenshots/dashboard.png)

[Research report](docs/phase-13-screenshots/research-report.png) · [Company comparison](docs/phase-13-screenshots/comparison.png) · [Mobile workspace](docs/phase-13-screenshots/research-mobile.png) · [Admin console](docs/phase-13-screenshots/admin-1440.png)

## Architecture

```mermaid
flowchart LR
    UI[React and TypeScript] --> API[FastAPI]
    API --> DB[(MySQL)]
    API --> GRAPH[LangGraph supervisor]
    GRAPH --> R[Research agent]
    R --> RET[Retrieval agent]
    R --> F[Financial agent]
    RET --> CH[(Chroma and BM25)]
    F --> SEC[SEC XBRL facts]
    RET --> V[Verification agent]
    F --> V
    V --> REPORT[Report agent]
    REPORT --> DB
    GRAPH --> CP[(SQLite checkpoints)]
    DB --> API
    API -->|Authenticated SSE| UI
    EDGAR[SEC EDGAR filings] --> CH
```

The stack includes Python 3.12, FastAPI, Pydantic, SQLAlchemy, Alembic, MySQL 8, LangGraph, SQLite checkpoints, persistent ChromaDB, Google Gemini embeddings, Groq, React, TypeScript, Vite, TanStack Query and Recharts. See the complete [architecture diagrams](docs/architecture.md) for data, authentication, verification, streaming and persistence flows.

## Current local MVP status

Phase 13 and 14 introduce reproducible evaluations, security hardening, a measured keyword-cache improvement and CI configuration.

| Check | Measured result |
| --- | --- |
| Offline evaluation | 84/84 synthetic cases passed |
| Limited live evaluation | 14/16 verified, 1 provider-rate-limited, 1 qualitative review pending |
| Financial value assertions | 95/95 offline; 16/16 SEC-backed live |
| Supplemental calculation edge cases | 8/8 passed |
| Backend tests with local MySQL | 122 passed |
| Frontend tests | 21 passed |
| TypeScript, ESLint, production build | Passed |
| Document index | 413 unique chunks across two FY2026 annual filings |

All five companies have cached SEC facts dated December 19, 2026. The checked annual revenue, net income and assets are available for 2025 across all five, and 2026 for AAPL, MSFT and NVDA. AMZN and GOOGL return insufficient FY2026 annual data at this snapshot. Indexed qualitative coverage is currently AAPL (168 chunks) and MSFT (245 chunks). NVDA, AMZN and GOOGL have filing-discovery and financial data coverage, with document ingestion/indexing deferred. The [coverage report](evaluation/results/coverage.json) contains exact counts and accessions.

See [Phase 13 evaluation](docs/phase-13-ai-evaluation.md), [Phase 14 finalization](docs/phase-14-finalization.md), and [evaluation instructions](evaluation/README.md) for measured outcomes, known dependency advisories and limitations. CI runs offline backend and frontend checks on pushes and pull requests using an isolated MySQL service. Its configuration has been validated locally and awaits a GitHub Actions run.

## Evaluation quick start

From the repository root:

```powershell
.\.venv\Scripts\python.exe -m evaluation.run_evaluation --mode offline
.\.venv\Scripts\python.exe -m evaluation.edge_cases
.\.venv\Scripts\python.exe -m evaluation.coverage
.\.venv\Scripts\python.exe -m evaluation.run_evaluation --mode live --max-cases 16 --max-model-calls 4 --max-embedding-requests 12 --max-seconds 240
```

The last command uses configured provider credentials. Run it only within an authorized free-tier quota. Results are stored under `evaluation/results/`.

## Limitations and future improvements

The application is a local portfolio MVP. Live qualitative accuracy requires a larger independently reviewed dataset, provider quota restricts research throughput, and two annual filings are indexed. Some Python dependencies have known unresolved advisories. Local queues and authentication throttling are process-local. The Windows vector store has a documented size constraint. Future work includes additional SEC filings, expanded manual evaluation, dependency patches and deployment hardening. Phase 12 cloud integration and deployment remain deferred.

FinSight is a financial research aid. Its reports may be incomplete and should be checked against the cited original SEC disclosures before making financial decisions. It does not provide personalized investment advice.

## Phase 1 — Backend foundation

- Centralized Pydantic Settings with optional AI provider credentials.
- Synchronous MySQL integration with PyMySQL, pooled connections and request-scoped sessions.
- Eight relational models and an Alembic initial migration.
- Liveness and database readiness endpoints, consistent API errors, request IDs, duration logging and configurable CORS.
- Isolated automated tests and optional read-only MySQL checks.

See [Phase 1 implementation notes](docs/phase-01-backend-foundation.md) for schema decisions and verification.

## Phases 2 and 3 — SEC EDGAR and ingestion

The backend can now discover recent SEC annual and quarterly filings, download their original HTML, parse sections and financial tables, and save source-linked chunks for later indexing. Five companies are supported: AAPL, MSFT, NVDA, AMZN and GOOGL (including the GOOG alias).

Before using SEC endpoints, set `SEC_USER_AGENT` in `backend/.env` to the application name and your real contact email. See the [SEC EDGAR access guidelines](https://www.sec.gov/search-filings/edgar-search-assistance/accessing-edgar-data).

From `backend/`:

```powershell
..\.venv\Scripts\python.exe -m alembic upgrade head
..\.venv\Scripts\python.exe -m app.cli seed
..\.venv\Scripts\python.exe -m app.cli facts AAPL
```

Enable ingestion for local development and run the backend on loopback:

```powershell
$env:INGESTION_ENABLED = "true"
..\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --no-access-log
```

Use the Swagger interface at [http://localhost:8000/docs](http://localhost:8000/docs) or these PowerShell requests in another terminal. Phase 9/10 requires authentication for ingestion, indexing, search, RAG and financial endpoints. Create an administrator with the interactive CLI described in the [authentication guide](docs/phase-09-10-memory-streaming-authentication.md), then obtain a bearer header with login:

```powershell
$credentials = @{email="admin@example.com";password=Read-Host "Password" -MaskInput} | ConvertTo-Json
$login = Invoke-RestMethod http://localhost:8000/api/auth/login -Method Post -ContentType 'application/json' -Body $credentials
$headers = @{Authorization="Bearer $($login.access_token)"}
Invoke-RestMethod http://localhost:8000/api/companies
Invoke-RestMethod 'http://localhost:8000/api/companies/AAPL/filings?form_type=10-K&limit=2'
$job = Invoke-RestMethod http://localhost:8000/api/documents/ingest -Method Post -ContentType 'application/json' -Body '{"ticker":"AAPL","form_type":"10-K"}' -Headers $headers
Invoke-RestMethod "http://localhost:8000/api/ingestion/$($job.id)" -Headers $headers
Invoke-RestMethod "http://localhost:8000/api/documents/$($job.filing_id)" -Headers $headers
```

The optional `accession_number` field selects a particular recent filing instead of the newest matching filing. The ingestion CLI can also run one filing synchronously using `python -m app.cli ingest AAPL --form 10-K`. Enable local ingestion first.

| Endpoint | Purpose |
| --- | --- |
| GET /api/companies | Supported seeded companies |
| GET /api/companies/{ticker} | Company identity and canonical ticker |
| GET /api/companies/{ticker}/filings | Recent filings by form and limit |
| GET /api/documents | Persisted filings, filter by ticker and status |
| POST /api/documents/ingest | Queue one filing for local ingestion |
| GET /api/ingestion/{job_id} | Ingestion status and safe error details |
| GET /api/documents/{filing_id} | Filing metadata and processing jobs |

The local worker is an in-process background task with two concurrent workers. Keep the application bound to loopback while ingestion is enabled.

### Generated files

```text
storage/
  raw/{cik}/{accession}/filing.html
  facts/{cik}/{snapshot_date}.json
  parsed/{cik}/{accession}/document.json
  parsed/{cik}/{accession}/chunks.json
  cache/
  chroma/
```

Files are gitignored. Read [Phases 2/3 implementation notes](docs/phase-02-03-financial-ingestion.md) for details on SEC limits, statuses, parsing and verification.

## Phases 4 and 5 — Financial retrieval and RAG

Completed filings can be indexed into local ChromaDB. The backend implements Google text embeddings, semantic retrieval, BM25 keyword ranking, reciprocal rank fusion (RRF), and a single-agent Groq financial research service. Answers are assembled from claims whose evidence IDs match selected passages and persisted SEC filing metadata.

The defaults are `models/gemini-embedding-001` for embeddings and `openai/gpt-oss-120b` for generation. Configure `GOOGLE_API_KEY` and `GROQ_API_KEY` in the private backend .env. Keys are only needed when their provider is invoked.

From `backend/`, enable the local AI functionality and index the existing Apple filing:

```powershell
$env:AI_ENABLED = "true"
..\.venv\Scripts\python.exe -m app.rag.cli index --ticker AAPL
..\.venv\Scripts\python.exe -m app.rag.cli status
..\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --no-access-log
```

The indexing command processes only the company's completed filings, skips unchanged chunk IDs and content hashes, and can safely resume after a partial failure. To index one filing directly, use `index --filing-id <id>`. Choose a separate collection or persistent directory when changing the embedding model.

| Method and path | Purpose |
| --- | --- |
| POST /api/indexing/filings/{filing_id} | Index one completed filing |
| GET /api/indexing/status | Collection identity, dimensions, companies and counts |
| POST /api/search | Semantic, keyword or hybrid retrieval |
| POST /api/rag/query | Single-agent financial answer and verified filing citations |

Examples in a second PowerShell terminal:

```powershell
Invoke-RestMethod http://localhost:8000/api/indexing/status -Headers $headers
Invoke-RestMethod http://localhost:8000/api/search -Method Post -ContentType 'application/json' -Body '{"query":"What are the major risk factors?","ticker":"AAPL","fiscal_year":2026,"retrieval_mode":"hybrid","top_k":5}' -Headers $headers
Invoke-RestMethod http://localhost:8000/api/rag/query -Method Post -ContentType 'application/json' -Body '{"question":"What are Apple’s major business risk factors?","ticker":"AAPL","fiscal_year":2026}' -Headers $headers
```

The API permits explicit ticker, CIK, fiscal year, reporting period, form, section and accession filters. When company or period selection is ambiguous, it returns a clarification request rather than blending unrelated filings.

Chroma persists under `storage/chroma/local/`. Windows uses Chroma's Python segment implementation and compatible HNSW wheel to keep the portfolio-sized local index in its persistent brute-force buffer, avoiding a reproduced native-index crash. Keep each Windows collection below 5,000 vectors. The original native collection is retained separately under `storage/chroma/`. See [Phase 4/5 implementation notes](docs/phase-04-05-financial-rag.md) for detail.

## Phase 6 — Deterministic financial analysis

Financial tools resolve SEC XBRL facts against the source filing's reporting dates and accession metadata. The service calculates financial ratios with Decimal arithmetic, compares two supported companies, and returns historical annual trends. Numerical questions for supported metrics in the RAG API route to these tools with structured financial evidence.

No additional embeddings, model calls, or database migrations are needed for these financial operations. They use the existing XBRL snapshots and fetch missing company data through the SEC client when needed. Use the existing local development configuration (`APP_ENV=development`, `AI_ENABLED=true`) and start the backend on loopback.

| Method and path | Purpose |
| --- | --- |
| GET /api/financial/{ticker}/metrics | XBRL facts by fiscal year, optional period, metric and as-of date |
| GET /api/financial/{ticker}/ratios | Nine annual calculations with input facts and citations |
| GET /api/financial/{ticker}/trends | Annual metric and year-over-year values over a year range |
| POST /api/financial/compare | Two-company annual comparison |

Example PowerShell requests:

```powershell
Invoke-RestMethod 'http://localhost:8000/api/financial/AAPL/metrics?fiscal_year=2026&metric=revenue&metric=net_income' -Headers $headers
Invoke-RestMethod 'http://localhost:8000/api/financial/AAPL/ratios?fiscal_year=2026' -Headers $headers
Invoke-RestMethod 'http://localhost:8000/api/financial/AAPL/trends?metric=revenue&start_year=2024&end_year=2026' -Headers $headers
Invoke-RestMethod http://localhost:8000/api/financial/compare -Method Post -ContentType 'application/json' -Body '{"tickers":["AAPL","MSFT"],"fiscal_year":2026,"metrics":["revenue","net_profit_margin","free_cash_flow"]}' -Headers $headers
Invoke-RestMethod http://localhost:8000/api/rag/query -Method Post -ContentType 'application/json' -Body '{"ticker":"AAPL","fiscal_year":2026,"question":"Calculate net profit margin and free cash flow"}' -Headers $headers
```

Annual facts use the default `fiscal_period=FY`. Direct quarterly facts support Q1, Q2 and Q3, whereas financial ratios and comparisons use annual periods. Supply `as_of=YYYY-MM-DD` to exclude filings made after the specified date. Missing or ambiguous facts have explicit statuses; Decimal values are serialized as strings.

The verified Apple and Microsoft FY 2026 examples are recorded in [Phase 6 financial tools documentation](docs/phase-06-financial-tools.md), along with the formulas, source verification and available LangChain tools.

## Phases 7 and 8 — Multi-agent research and claim verification

FinSight now has a compiled LangGraph research workflow. The supervisor plans the research, the research agent checks available sources, retrieval and financial agents collect evidence, the verification agent checks claims, and the report agent assembles verified findings. Financial calculations use the existing deterministic tools. Qualitative claims must pass filing metadata checks and an independent structured evidence-support assessment.

Research jobs, reports and ordered operational events are persisted in MySQL.

## Phases 9 and 10 — Conversation memory and authenticated research

Create an account using `POST /api/auth/register`, then log in using `POST /api/auth/login`. Send the returned access token in the Authorization bearer header. Research submission returns HTTP 202 with a research and conversation ID. Poll the job or stream its persisted SSE progress.

From `backend/`, generate a strong local JWT key and apply the latest additive migration:

```powershell
$env:JWT_SECRET = ..\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(48))"
$env:AI_ENABLED = "true"
..\.venv\Scripts\python.exe -m alembic upgrade head
..\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --no-access-log
```

Use a stable, securely stored JWT secret across restarts. See [Phases 9/10 API and operations](docs/phase-09-10-memory-streaming-authentication.md) for authentication, follow-ups, saved reports, feedback, checkpointing and frontend integration. Existing financial, search and RAG endpoints require a bearer token. Ingestion and indexing require an administrator.

## Backend structure

```text
backend/
  .env                 # local configuration (gitignored)
  app/
    main.py            # FastAPI application
    config.py           # settings
    api/routes/health.py
    core/               # exception handling and request logging
    database/           # SQLAlchemy base, engine and sessions
    models/             # ORM entities and enums
    schemas/            # API error schema
    services/           # reserved for application services
  migrations/           # Alembic environment and versions
  tests/
  alembic.ini
  pytest.ini
  requirements.txt
```

## Local setup

Install Python 3.12, MySQL 8 (8.0.16 or later for enforced check constraints), and Node.js with npm. From the repository root in PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend\requirements-lock.txt
if (-not (Test-Path backend\.env)) { Copy-Item .env.example backend\.env }
```

Reuse an existing virtual environment and existing `backend/.env` if present. Edit the local environment file privately; it is loaded relative to the backend directory, and process environment variables take precedence.

| Variable | Purpose |
| --- | --- |
| `APP_NAME`, `APP_ENV` | Application name and environment |
| `DB_HOST`, `DB_PORT`, `DB_NAME` | MySQL host, port (3306), database (finsight_ai) |
| `DB_USER`, `DB_PASSWORD` | MySQL account credentials |
| `CORS_ALLOWED_ORIGINS` | JSON list of allowed origins, e.g. `["http://localhost:5173"]` |
| `LOG_LEVEL` | DEBUG, INFO, WARNING, ERROR or CRITICAL (INFO by default) |
| `JWT_SECRET` | Strong signing secret for JWT access tokens |
| `GROQ_API_KEY`, `GOOGLE_API_KEY` | Optional provider keys, unused in Phase 1 |
| `AI_ENABLED` | Enables authenticated AI endpoints (false by default) |
| `LLM_PROVIDER`, `GROQ_MODEL`, `LLM_TEMPERATURE`, `LLM_MAX_TOKENS` | Groq generation settings |
| `EMBEDDING_PROVIDER`, `EMBEDDING_MODEL`, `EMBEDDING_BATCH_SIZE`, `EMBEDDING_TOKENS_PER_MINUTE` | Embedding provider, model and pacing |
| `AI_TIMEOUT_SECONDS`, `AI_RETRY_LIMIT` | Provider timeout and bounded retry settings |
| `VECTOR_STORE`, `CHROMA_PERSIST_DIRECTORY`, `CHROMA_COLLECTION_NAME` | Persistent vector collection identity and path |
| `RETRIEVAL_TOP_K`, `RETRIEVAL_CANDIDATE_K`, `RRF_K`, `RAG_CONTEXT_CHARS` | Retrieval, ranking and context budget |
| `HUGGINGFACE_MODEL_PATH` | Optional existing local all-MiniLM-L6-v2 model directory |
| `STORAGE_PROVIDER` | Local file storage settings |
| `SEC_USER_AGENT` | Declared application name and contact email for SEC requests |
| `SEC_TIMEOUT_SECONDS`, `SEC_MAX_RESPONSE_BYTES` | Per-request HTTP timeout and decoded response limit |
| `SEC_REQUESTS_PER_SECOND`, `SEC_RETRY_LIMIT`, `SEC_CACHE_SECONDS` | SEC throttling, bounded retries and JSON cache lifetime |
| `STORAGE_ROOT` | Local storage path (relative to repository root or absolute) |
| `CHUNK_SIZE`, `CHUNK_OVERLAP` | Approximate token budget and overlap |
| `INGESTION_ENABLED` | Set true only for explicit local development ingestion (false by default) |
| `MAX_RETRIES`, `MAX_MODEL_CALLS` | Limits for future workflows |

### MySQL and migrations

Start the MySQL service. If the development database or its account does not exist, an authorized MySQL administrator can create them using the following statements in a private MySQL session. Replace the example account and password with your own values, and use the account's actual connection host.

```sql
CREATE DATABASE IF NOT EXISTS finsight_ai
  CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE USER IF NOT EXISTS 'finsight_app'@'localhost'
  IDENTIFIED BY 'replace-with-a-strong-local-password';
GRANT SELECT, INSERT, UPDATE, DELETE, CREATE, ALTER, INDEX, REFERENCES
  ON finsight_ai.* TO 'finsight_app'@'localhost';
```

Set `DB_USER` and `DB_PASSWORD` in `backend/.env` to a working MySQL account with migration permissions. If the account already exists, verify its credentials and grants through MySQL administration. For a new Phase 1 schema, check that the target database has no conflicting tables before running the upgrade. If any of the eight tables already exist without a corresponding revision, inspect the schema first because MySQL DDL can partially succeed before an error.

```powershell
cd backend
..\.venv\Scripts\python.exe -m alembic heads
..\.venv\Scripts\python.exe -m alembic current
..\.venv\Scripts\python.exe -m alembic upgrade head --sql
..\.venv\Scripts\python.exe -m alembic upgrade head
..\.venv\Scripts\python.exe -m alembic current
..\.venv\Scripts\python.exe -m alembic check
```

The expected current revision is `0003_research_auth`. The initial migration creates the eight application tables and Alembic's version tracking table. The second migration retains the primary SEC document name and permits an unknown fiscal year.

### Start the application

From `backend/`:

```powershell
..\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --no-access-log
```

From the repository root, in a second terminal:

```powershell
cd frontend
npm install
npm run dev
```

The backend runs on `http://localhost:8000` and the frontend on `http://localhost:5173`.

| Endpoint | Purpose |
| --- | --- |
| GET / | Application name, version, status and existing startup message |
| GET /health | Lightweight liveness check |
| GET /ready | Executes SELECT 1 and returns 200 when the database responds or 503 when unavailable |
| GET /docs | Interactive Swagger API documentation |
| GET /openapi.json | OpenAPI schema |

Errors use a JSON envelope with `code`, `message`, and `request_id`. Responses include the `X-Request-ID` header for correlation with application logs.

### Tests

From `backend/`:

```powershell
..\.venv\Scripts\python.exe -m pytest -q
```

Unit tests use mocked SEC responses, an HTML fixture and disposable in-memory SQLite databases for relational and pipeline checks. MySQL-specific DDL is compiled independently, and the read-only integration tests verify the real schema and migration revision.

After applying the migration, opt in to the read-only MySQL tests, which check connectivity, schema columns and migration status:

```powershell
$env:RUN_MYSQL_INTEGRATION = "1"
..\.venv\Scripts\python.exe -m pytest -m mysql -q
Remove-Item Env:RUN_MYSQL_INTEGRATION
```


## Phase 11 – React financial research workspace

The frontend now integrates the real FastAPI authentication, financial tools, company discovery, research jobs, authenticated SSE progress, cited reports, history, saved reports, feedback and admin console. It provides dark/light themes and responsive layouts.

From `frontend/`:

```powershell
npm ci
npm run dev -- --host localhost --port 5173
npm run typecheck
npm run lint
npm run test
npm run build
```

The frontend expects `VITE_API_BASE_URL=http://localhost:8000` by default. Register and log in at [the local frontend](http://localhost:5173). For complete setup, API contracts, authentication, streaming, screenshots and testing see the [Phase 11 frontend integration guide](docs/phase-11-frontend-integration.md).
