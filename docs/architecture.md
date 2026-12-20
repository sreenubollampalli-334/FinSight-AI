# FinSight AI architecture

The local MVP integrates a React research workspace, FastAPI, MySQL, SEC EDGAR, persistent ChromaDB and SQLite LangGraph checkpoints. Runtime credentials stay server-side. Each research execution gets isolated graph state and provider/call counters.

## 1. Overall system

```mermaid
flowchart LR
  U[Browser: React] <-->|REST and SSE| A[FastAPI]
  A --> D[(MySQL users, jobs, reports)]
  A --> G[LangGraph executor]
  G --> F[FinancialService]
  G --> R[HybridSearch]
  G --> V[Verification]
  G --> C[(SQLite checkpoints)]
  F --> S[Local SEC snapshots]
  R --> H[(Persistent ChromaDB)]
  R --> E[Gemini embeddings]
  V --> L[Groq structured output]
  A --> I[SEC ingestion]
  I --> S
  I --> H
```

## 2. SEC ingestion

```mermaid
flowchart TD
  C[Company identifier] --> S[SEC submissions discovery]
  S --> P[Validated accession and primary document]
  P --> J[Queued ingestion job in MySQL]
  J --> H[Download and validate HTML]
  H --> F[Store raw filing and checksum]
  F --> T[Parse and chunk]
  T --> M[Completed filing metadata]
```

## 3. Document parsing

```mermaid
flowchart LR
  R[Raw HTML] --> P[BeautifulSoup and lxml]
  P --> S[Sections and financial tables]
  S --> T[Token-bounded chunks]
  T --> C[Stable chunk IDs and source metadata]
  C --> J[Local JSON]
```

## 4. Embedding and indexing

```mermaid
flowchart TD
  J[Completed filing chunks] --> M[Metadata and content hash validation]
  M --> D{Already indexed?}
  D -->|Yes| K[Reuse vector]
  D -->|New or changed| E[Controlled Gemini batch]
  E --> V[Validate dimensions]
  V --> C[(Local Chroma collection)]
  C --> R[Verify persisted IDs]
  K --> R
```

## 5. Hybrid retrieval

```mermaid
flowchart TD
  Q[Question and explicit filters] --> P[Query processor]
  P --> F[Company year filing section filtering]
  F --> S[Semantic vector search]
  F --> B[BM25 keyword search]
  S --> R[Reciprocal rank fusion]
  B --> R
  R --> U[Unique ranked evidence]
```

Semantic-only and keyword-only modes are also available. The keyword index caches tokenized records and filtered BM25 indexes by Chroma revision.

## 6. Six-agent workflow

```mermaid
flowchart TD
  S[Supervisor] --> R[Research]
  S -->|Clarification or unsupported| P[Report]
  R -->|Document task| D[Retrieval]
  R -->|Financial task| F[Financial analysis]
  R -->|No work| P
  D -->|Pending financial tools| F
  F -->|Pending evidence| D
  D --> V[Verification]
  F --> V
  V -->|Targeted retry| D
  V -->|Financial retry| F
  V -->|Verified, exhausted or stopped| P
  P --> E([End])
```

## 7. Financial tools

```mermaid
flowchart LR
  P[Typed plan] --> A[Tool allowlist and schema]
  A --> S[FinancialService]
  S --> X[XBRL parser and fact resolver]
  X --> D[Decimal calculations]
  D --> C[Original inputs and citations]
  C --> V[Deterministic verification]
```

## 8. Verification retry loop

```mermaid
flowchart TD
  C[Proposed claims] --> G[Company, dates, sources and evidence-ID gate]
  G --> N[Recompute numeric claims]
  G --> L[Qualitative evidence-support assessment]
  N --> V{Supported?}
  L --> V
  V -->|Yes| R[Verified claim]
  V -->|No| B{Retry budget and useful next evidence?}
  B -->|Yes| T[Targeted retrieval or tool retry]
  T --> C
  B -->|No| X[Reject and disclose limitation]
  R --> P[Report]
  X --> P
```

## 9. Conversation context

```mermaid
flowchart LR
  Q[Follow-up question] --> O[Authenticated owner and conversation]
  O --> H[Recent completed or partial claims]
  H --> B[Bounded ticker, year and metric extraction]
  B --> M[Resolve references; explicit filters prevail]
  M --> P[New graph execution]
```

## 10. Persistent checkpoints

```mermaid
flowchart LR
  J[MySQL research job] --> T[Unique checkpoint thread ID]
  T --> G[Compiled graph with SQLite saver]
  G --> C[(Checkpoint snapshots)]
  C --> I[Owner-scoped inspection]
  G --> R[Persist final report in MySQL]
```

The supported internal report-only continuation avoids replaying external calls. Startup marks abandoned active jobs failed. Automatic crash recovery is deferred.

## 11. JWT authentication

```mermaid
sequenceDiagram
  participant B as Browser
  participant A as API
  participant M as MySQL
  B->>A: Login email and password
  A->>M: Read account and Argon2 hash
  A-->>B: Access JWT and HttpOnly refresh cookie
  B->>A: Authorization Bearer JWT
  A->>A: Validate signature, issuer, audience, expiry and type
  A->>M: Resolve active account and ownership
  A-->>B: Scoped result
```

## 12. Refresh rotation

```mermaid
sequenceDiagram
  participant B as Browser
  participant A as API
  participant M as MySQL
  B->>A: Refresh cookie and signed CSRF header
  A->>M: Lock hashed token family
  alt Valid token
    A->>M: Revoke old and persist replacement hash
    A-->>B: New access token and cookies
  else Reused token
    A->>M: Revoke token family
    A-->>B: 401
  end
```

## 13. Research lifecycle

```mermaid
stateDiagram-v2
  [*] --> queued
  queued --> running
  queued --> cancelled
  running --> completed
  running --> partial
  running --> insufficient_evidence
  running --> clarification_required
  running --> failed
  running --> cancelled
```

## 14. SSE progress

```mermaid
sequenceDiagram
  participant C as Frontend
  participant A as FastAPI
  participant D as MySQL
  participant G as Graph worker
  C->>A: POST research
  A->>D: Persist queued job
  A-->>C: 202 and job ID
  C->>A: Authenticated stream with Last-Event-ID
  G->>D: Ordered research events
  A->>D: Read events after cursor
  A-->>C: SSE data and heartbeats
  G->>D: Final report and terminal event
  A-->>C: Terminal event
  C->>A: Fetch persisted report
```

## 15. Database relationships

```mermaid
erDiagram
  USERS ||--o{ CONVERSATIONS : owns
  USERS ||--o{ RESEARCH_JOBS : owns
  USERS ||--o{ REFRESH_TOKENS : owns
  USERS ||--o{ SAVED_REPORTS : bookmarks
  USERS ||--o{ FEEDBACK : gives
  CONVERSATIONS ||--o{ RESEARCH_JOBS : contains
  RESEARCH_JOBS ||--o| REPORTS : produces
  RESEARCH_JOBS ||--o{ RESEARCH_EVENTS : records
  RESEARCH_JOBS ||--o{ FEEDBACK : receives
  REPORTS ||--o{ SAVED_REPORTS : referenced
  COMPANIES ||--o{ FILINGS : publishes
  FILINGS ||--o{ INGESTION_JOBS : processed
```

MySQL is authoritative for user-owned workspace state, UTC timestamps, job status and unique event sequences. Chroma stores source-linked text and embeddings, local storage contains original and parsed filings plus cached companyfacts and submissions, and SQLite stores graph checkpoints. No provider credentials or database sessions enter graph state. Request deadlines, bounded retries, allowed tools and cancellation boundaries limit external operations. Failures are surfaced through structured API error codes, terminal lifecycle events and partial reports with limitations.

