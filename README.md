# FinSight AI

FinSight AI is a multi-agent financial research assistant under development. The backend uses FastAPI, SQLAlchemy and MySQL 8, and the frontend uses React, TypeScript and Vite.

## Phase 1 — Backend foundation

- Centralized Pydantic Settings with optional AI provider credentials.
- Synchronous MySQL integration with PyMySQL, pooled connections and request-scoped sessions.
- Eight relational models and an Alembic initial migration.
- Liveness and database readiness endpoints, consistent API errors, request IDs, duration logging and configurable CORS.
- Isolated automated tests and optional read-only MySQL checks.

See [Phase 1 implementation notes](docs/phase-01-backend-foundation.md) for schema decisions and verification.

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
| `SEC_USER_AGENT` | Future SEC integration configuration |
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

The expected current revision is `0001_backend_foundation`. This initial migration creates the eight application tables and Alembic's version tracking table. The downgrade removes application tables and should only be used on a disposable schema.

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

Unit tests use mocks and an in-memory SQLite database for relational checks. The initial migration is exercised locally against that disposable database, and MySQL-specific DDL is compiled independently.

After applying the migration, opt in to the read-only MySQL tests, which check connectivity, schema columns and migration status:

```powershell
$env:RUN_MYSQL_INTEGRATION = "1"
..\.venv\Scripts\python.exe -m pytest -m mysql -q
Remove-Item Env:RUN_MYSQL_INTEGRATION
```
