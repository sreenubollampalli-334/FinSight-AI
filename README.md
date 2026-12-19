# FinSight AI

FinSight AI is a multi-agent financial research assistant under development. The backend uses FastAPI, SQLAlchemy and MySQL 8, and the frontend uses React, TypeScript and Vite.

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

Use the Swagger interface at [http://localhost:8000/docs](http://localhost:8000/docs) or these PowerShell requests in another terminal:

```powershell
Invoke-RestMethod http://localhost:8000/api/companies
Invoke-RestMethod 'http://localhost:8000/api/companies/AAPL/filings?form_type=10-K&limit=2'
$job = Invoke-RestMethod http://localhost:8000/api/documents/ingest -Method Post -ContentType 'application/json' -Body '{"ticker":"AAPL","form_type":"10-K"}'
Invoke-RestMethod "http://localhost:8000/api/ingestion/$($job.id)"
Invoke-RestMethod "http://localhost:8000/api/documents/$($job.filing_id)"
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
| `CORS_ORIGINS` | JSON list of allowed origins, e.g. `["http://localhost:5173"]` |
| `LOG_LEVEL` | DEBUG, INFO, WARNING, ERROR or CRITICAL (INFO by default) |
| `JWT_SECRET` | Reserved for future authentication |
| `GROQ_API_KEY`, `GOOGLE_API_KEY` | Optional provider keys, unused in Phase 1 |
| `LLM_PROVIDER`, `EMBEDDING_PROVIDER` | Future model providers |
| `VECTOR_STORE`, `STORAGE_PROVIDER` | Future vector and local file storage settings |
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

The expected current revision is `0002_filing_metadata`. The initial migration creates the eight application tables and Alembic's version tracking table. The second migration retains the primary SEC document name and permits an unknown fiscal year.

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
