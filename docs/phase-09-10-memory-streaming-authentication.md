# Phase 9 and 10 – Research lifecycle and authentication

## Setup

Install backend requirements, apply Alembic migration `0003_research_auth` and configure the settings in `.env.example`. Generate a stable random secret of at least 32 bytes for HS256 (48 for HS384 and 64 for HS512). Keep the actual backend .env private. Production requires HTTPS and secure cookies. The existing inactive development research owner is retained in MySQL, and its resources remain inaccessible to newly registered users.

From backend:

```powershell
..\.venv\Scripts\python.exe -m pip install -r requirements.txt
..\.venv\Scripts\python.exe -m alembic upgrade head
..\.venv\Scripts\python.exe -m app.research_cli --email admin@example.com --name "FinSight Admin"
..\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Configure JWT_SECRET, JWT_ALGORITHM, JWT_ISSUER, JWT_AUDIENCE, ACCESS_TOKEN_EXPIRE_MINUTES, REFRESH_TOKEN_EXPIRE_DAYS, COOKIE_SECURE, COOKIE_SAMESITE and CORS_ALLOWED_ORIGINS. CORS_ALLOWED_ORIGINS is a JSON list of explicit origins. AI_ENABLED controls research and AI endpoints. INGESTION_ENABLED controls the existing ingestion feature. MAX_REQUEST_BYTES and AUTH_RATE_LIMIT bound request size and authentication attempts per IP in this process.

## Authentication

Public registration accepts email, full_name and password (12–1024 characters). The server normalizes email and hashes passwords with Argon2. Roles are assigned on the server. Login returns a short-lived access JWT containing issuer, audience, subject, issued-at, expiry, ID and access type. The token signature uses the explicitly configured HMAC algorithm. Each authenticated request checks the current user and active status. Login and refresh return Cache-Control: no-store.

The opaque refresh token is delivered in a HttpOnly cookie scoped to /api/auth. Only its SHA-256 hash is stored in MySQL. Rotation locks the token family, revokes the previous token and creates its replacement in one transaction. Reuse of a replaced token revokes the entire family. Logout revokes the family and clears both cookies. Access tokens expire independently. Browser refresh/logout require the signed CSRF cookie value in X-CSRF-Token and validate Origin against the allowed origins. Keep access and CSRF tokens in memory and use HTTPS in production.

## API endpoints

All endpoints below except registration and login require authentication or the signed refresh-cookie flow.

| Method | Path | Result |
| --- | --- | --- |
| POST | /api/auth/register | Create a USER account |
| POST | /api/auth/login | Access token, profile and cookie session |
| POST | /api/auth/refresh | Rotate refresh token and issue access token |
| POST | /api/auth/logout | Revoke refresh token family |
| GET | /api/auth/me | Safe current profile |
| POST | /api/conversations | Create with { "title": "Apple" } |
| GET | /api/conversations | Paginated owned conversations |
| GET | /api/conversations/{id} | Conversation and paginated history |
| PATCH | /api/conversations/{id} | Rename with title |
| DELETE | /api/conversations/{id} | Archive conversation |
| POST | /api/research | Queue research; HTTP 202 |
| GET | /api/history | Paginated question, ticker, status and date filters |
| GET | /api/research/{id} | Job status |
| GET | /api/research/{id}/events | Persisted ordered progress |
| GET | /api/research/{id}/stream | Authenticated SSE |
| GET | /api/research/{id}/checkpoint | Owner-scoped snapshot metadata |
| POST | /api/research/{id}/cancel | Request cooperative cancellation |
| GET | /api/reports/{id} | Structured report by research ID |
| POST | /api/reports/{id}/save | Save completed or partial report |
| DELETE | /api/reports/{id}/save | Remove bookmark |
| GET | /api/reports/saved | Paginated bookmarks |
| POST | /api/research/{id}/feedback | Create or update rating (1–5) and optional comment |
| GET | /api/research/{id}/feedback | Get own feedback |

History uses offset and limit, question, ticker, status, date_from, date_to and sort=newest/oldest. All private resource lookups include the user's ID. Unauthorized ownership returns 404. Admin-only indexing and ingestion operations use the stored role.

## Conversation and job execution

Submit a question with optional conversation_id, tickers, fiscal_year and other existing research filters.

```json
{"question":"What was Apple's revenue in fiscal year 2026?"}
```

For the next question, send the conversation ID returned from submission.

```json
{"conversation_id":"<conversation-id>","question":"What about its net profit margin?"}
```

The service extracts company, year and metric context from recent verified claims of the same conversation. Explicit question text and filters take precedence. It resolves a single prior company/year when unambiguous, and an explicit comparison reference can combine the prior company with the named company. The supervisor requests clarification if required information is unavailable. The context budget is set by MAX_CONVERSATION_MESSAGES, MAX_CONVERSATION_CONTEXT_TOKENS, MAX_CONVERSATION_SUMMARY_CHARS and MAX_RETAINED_CONVERSATION_CONTEXT. Prior claims only guide selection of new research; each run uses fresh evidence, counters and verification.

Queued jobs execute in a bounded in-process pool (MAX_CONCURRENT_RESEARCH_JOBS, MAX_PENDING_RESEARCH_JOBS). The same conversation may have one active job. Normal outcomes are completed, partial, insufficient_evidence, clarification_required, failed and cancelled. Startup marks abandoned queued/running jobs failed with RESEARCH_INTERRUPTED. Run one worker process for this MVP. Cancellation marks queued jobs terminal or signals running jobs at cooperative boundaries. In-flight blocking provider calls finish or time out before the next cancellation boundary. SSE disconnection has no effect on the job.

## Checkpoints

The existing synchronous StateGraph uses LangGraph SqliteSaver at CHECKPOINT_DB_PATH (default storage/checkpoints/research.sqlite3). Each research job has a separate checkpoint thread ID. State contains typed research payloads and operational statistics; runtime dependencies remain in RunContext. SQLite uses a connection per execution and a busy timeout. The checkpoint metadata API reopens the SQLite store and retrieves the persisted state with graph.get_state. MySQL remains the source of ownership, report and job lifecycle data. The internal report-only continuation helper restores a checkpoint with exactly one pending deterministic report node and restores its previous counters. It rejects all other pending nodes. No automatic provider/tool replay is performed. Keep the database and WAL together on local storage, restrict filesystem permissions, and retain checkpoints while the relevant research is active. Recommended retention is at least 30 days after a terminal job, with older checkpoints reviewed and backed up before explicit maintenance. Use the supported SqliteSaver.delete_thread operation on the selected terminal thread ID, with the backend stopped. No automatic deletion runs in the MVP. 

## Streaming and frontend contract

Use fetch with Authorization because native EventSource cannot set bearer headers. Use credentials: "include" for login, refresh and logout. Keep access tokens in memory; retain the returned CSRF value in memory or read the same-site finsight_csrf cookie.

```javascript
const response = await fetch(api + "/api/research/" + researchId + "/stream", {
  headers: { Authorization: "Bearer " + accessToken, "Last-Event-ID": String(lastSequence) },
  signal: abortController.signal
});
const reader = response.body.getReader();
```

Parse SSE frames separated by a blank line with a streaming UTF-8 decoder. The persisted numeric id is sequence; events include event_type, research_id, timestamp, agent_name, message, statistics, error_code and final_status when applicable. Heartbeat frames omit SSE id and do not advance the cursor. Reconnect with the last successfully processed sequence, initially -1. Deduplicate by sequence. The server closes after terminal events are replayed. For a 401, refresh using POST /api/auth/refresh with credentials and X-CSRF-Token then reconnect. A 404 indicates inaccessible/missing research. Do not put tokens in query strings.

## Testing and limitations

```powershell
$env:RUN_MYSQL_INTEGRATION='1'
..\.venv\Scripts\python.exe -m pytest -q
# Opt-in live integration creates test accounts and deterministic reports.
..\.venv\Scripts\python.exe live_phase910_smoke.py
```

Use deterministic financial questions to avoid LLM and embedding quota. The app uses a single-process research executor and rate limiter; distributed coordination and durable job resumption require additional infrastructure. Checkpoints contain research data and require local filesystem security. Historical legacy jobs retain their original ownership. A running request may take until its bounded provider timeout to stop.


### Frontend request examples

Registration uses JSON `{"email":"reader@example.com","full_name":"Reader","password":"a long unique passphrase"}`. HTTP 201 returns id, email, full_name, role, is_active, created_at and updated_at. Login uses email and password and returns access_token, token_type, expires_in, user and csrf_token, plus the refresh/CSRF Set-Cookie headers. An example authenticated submission:

```javascript
const login = await fetch(api + "/api/auth/login", {
  method: "POST", credentials: "include",
  headers: {"Content-Type": "application/json"},
  body: JSON.stringify({email, password})
});
const session = await login.json();
const auth = {Authorization: "Bearer " + session.access_token};
const queued = await fetch(api + "/api/research", {
  method: "POST", headers: {...auth, "Content-Type": "application/json"},
  body: JSON.stringify({question: "What was Apple's revenue in fiscal year 2026?"})
});
const job = await queued.json();
const progress = await fetch(api + "/api/research/" + job.research_id, {headers: auth});
```

Refresh uses POST with credentials included and X-CSRF-Token set to the last returned csrf_token. A successful response replaces the access/CSRF values in memory. For logout, use the same cookie and CSRF contract, then clear the in-memory session. The standard error response includes code, message and request_id. Typical statuses are 401 (authentication), 403 (permissions/CSRF), 404 (inaccessible resource), 409 (busy conversation/conflict), 413 (size limit), 422 (validation), 429 (rate/queue limit) and 503 (unavailable service). For cancellation, POST to the cancel route and continue polling until terminal. For conversation history, bookmark and feedback controls use the endpoints above with the bearer header. The history response contains items, total, offset and limit.

### Verification

The deterministic live smoke test exercises actual MySQL, SEC-backed financial data and the SQLite checkpointer, including concurrent refresh attempts and checkpoint retrieval from an independent backend interpreter. It creates local test users and report data by design. It uses an ephemeral process JWT signing secret and consumes no model or embedding quota. The automated suite uses temporary databases and mocked AI providers.

### Implementation inventory

- Authentication: app/auth/service.py, app/auth/dependencies.py, app/api/routes/auth.py, app/research_cli.py.
- Memory and checkpoints: app/memory/conversation.py, app/memory/checkpoints.py, existing graph/state/context and agents.
- Research lifecycle and events: app/services/research_service.py, app/api/routes/research.py, app/core/execution_deadline.py and app/main.py.
- Workspace: app/api/routes/workspace.py, app/api/routes/reports.py and existing financial/ingestion/indexing route dependencies.
- Persistence: app/models/entities.py, app/models/enums.py and migrations/versions/0003_research_auth.py. The migration adds conversations, refresh_tokens and saved_reports; adds optional conversation/checkpoint/cancellation fields to research_jobs; expands research statuses; adds feedback.updated_at.
- Security and settings: app/core/request_limits.py, app/core/exceptions.py, app/config.py, .env.example, .gitignore and backend dependency manifests.
- Tests: tests/test_auth.py, tests/conftest.py, expanded tests/test_multi_agent_research.py and the opt-in live_phase910_smoke.py, with earlier API regression fixtures updated for authorization.

### Acceptance results

| Capability | Verification |
| --- | --- |
| Persistent checkpoint and safe report-only restoration | Automated checkpoint test and separate live backend process |
| Conversation follow-ups and fresh execution | Apple FY 2026 revenue, margin and Microsoft comparison completed in MySQL |
| Queued lifecycle and cancellation | Automated cancellation, terminal status, queue limits and interrupted job coverage |
| Ordered SSE and replay | Automated formatting, heartbeat, disconnect and terminal replay; live terminal replay |
| Auth, refresh, roles and CSRF | Automated validation and authorization; live concurrent MySQL refresh rotation and token-family revocation |
| Resource ownership | Automated cross-user rejection and live two-user smoke |
| History, bookmarks, feedback | Automated and live authenticated API tests |
| MySQL schema migration | Applied revision 0003_research_auth; opt-in schema tests passed |

The full regression run recorded 117 passes, zero failures, zero skips, with existing ChromaDB deprecation warnings. The deterministic live smoke test completed all three requests with zero model or embedding calls. Qualitative provider smoke testing was omitted to preserve free-tier quota.
