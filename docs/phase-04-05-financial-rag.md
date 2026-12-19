# Phases 4 and 5 — Embeddings, hybrid retrieval and financial RAG

## Configuration and model availability

The default embedding provider is Google Gemini and the default generation provider is Groq. Model identifiers are configurable and validated by their providers. The configured credentials successfully listed `models/gemini-embedding-001` and `openai/gpt-oss-120b` in their respective live model catalogs. A small Google embedding request returned 3,072 dimensions.

| Environment variable | Default or purpose |
| --- | --- |
| AI_ENABLED | false; local development opt-in |
| LLM_PROVIDER | groq |
| GROQ_API_KEY | Private key |
| GROQ_MODEL | openai/gpt-oss-120b |
| LLM_TEMPERATURE / LLM_MAX_TOKENS | 0.1 / 1800 |
| EMBEDDING_PROVIDER | google |
| GOOGLE_API_KEY | Private key |
| EMBEDDING_MODEL | models/gemini-embedding-001 |
| EMBEDDING_BATCH_SIZE | 8 |
| EMBEDDING_TOKENS_PER_MINUTE | 12000, estimated conservative free-tier pacing |
| AI_TIMEOUT_SECONDS / AI_RETRY_LIMIT | 30 seconds / one retry |
| VECTOR_STORE | chroma |
| CHROMA_PERSIST_DIRECTORY | storage/chroma/local |
| CHROMA_COLLECTION_NAME | finsight-financial-v1 |
| RETRIEVAL_TOP_K / RETRIEVAL_CANDIDATE_K | 6 / 20 |
| RRF_K | 60 |
| RAG_CONTEXT_CHARS | 22000 evidence JSON characters |

Provider credentials are read privately from the existing backend environment. Permanent authentication and model errors are surfaced with controlled error codes. Temporary rate limits and transport failures receive bounded retries. The standard Google embedding method sends small synchronous groups of texts, pacing requests by an estimated token budget; it does not submit paid asynchronous batch jobs.

Groq's GPT-OSS model supports JSON schema output. See [Groq structured outputs](https://console.groq.com/docs/structured-outputs) and [Google Gemini embeddings](https://ai.google.dev/gemini-api/docs/embeddings). Actual quota and billing eligibility depend on the user's account. Use the verified free-tier settings for local testing and stop on quota errors.

### Optional local embeddings

An explicit Hugging Face configuration can use the existing all-MiniLM-L6-v2 model on disk. Install the optional dependencies only when using it:

```powershell
..\.venv\Scripts\python.exe -m pip install -r requirements-huggingface.txt
$env:EMBEDDING_PROVIDER = "huggingface"
$env:EMBEDDING_MODEL = "sentence-transformers/all-MiniLM-L6-v2"
$env:HUGGINGFACE_MODEL_PATH = "storage/models/all-MiniLM-L6-v2"
$env:CHROMA_COLLECTION_NAME = "finsight-minilm-v1"
```

Provide an already-downloaded model directory. The application loads it with local-files-only mode, returns 384-dimensional embeddings and never silently changes models or downloads weights.

## Vector persistence and indexing

The indexer accepts only completed filing records from MySQL. It loads their local chunks.json (the actual Phase 3 shape is a list with chunk_id, ticker, company_cik, accession_number, form_type, filing_date, fiscal_year, period_end, section, kind, source_url, text and content_hash). It validates metadata against the filing and checks the SHA-256 of each text. Embedding vectors must be nonempty, finite, consistently dimensioned and nonzero.

All metadata is converted to scalar Chroma-compatible values and absent values are omitted. Every collection records provider, model identifier and vector dimension. Switching models requires a separate collection or storage directory. Matching chunk IDs and identical content are skipped, metadata-only updates reuse existing vectors, and altered or new chunks are embedded in controlled batches. The service verifies written IDs, text and metadata after each upsert. Unsuccessful work is counted separately from ingestion status; re-running the command resumes unindexed chunks.

```powershell
cd backend
$env:AI_ENABLED = "true"
..\.venv\Scripts\python.exe -m app.rag.cli index --ticker AAPL
..\.venv\Scripts\python.exe -m app.rag.cli status
```

The original ChromaDB 1.5.9 native Windows engine reproduced an access violation during insertion, even with an isolated mock collection. Its eight genuinely generated embedding vectors were retained and validated against the original SEC chunks. The active directory is `storage/chroma/local/`; the Windows implementation uses the installed `chroma-hnswlib==0.7.5` and Chroma's Python segment API with a 5,000-vector buffer. This keeps vectors below the failing HNSW flush threshold while retaining persistent SQLite-backed Chroma storage and cosine search. The tested capacity is appropriate for the five-company portfolio MVP. Larger Windows collections require a separate collection or a stable native deployment environment. The initial native database was preserved under `storage/chroma/`.

## Retrieval architecture

1. Query processing resolves the five supported company names/tickers and explicit CIKs, with GOOG mapped to GOOGL. Explicit metadata filters take precedence. The application asks for clarification when it cannot identify one company or one reporting period.
2. Semantic search calls the configured query embedding provider and queries Chroma with metadata filters. Distances describe ranking and are not confidence values.
3. Keyword search tokenizes financial terminology, tickers and numeric expressions and ranks a filtered BM25 corpus. It caches the collection and filtered indexes and refreshes when the collection revision changes.
4. Hybrid retrieval combines the two ranked candidate lists using the formula `sum(1 / (60 + rank))`, merges by stable chunk ID and orders equal scores by chunk ID. Default candidate and final limits are 20 and 6.
5. A dedicated financial research prompt presents the selected passages as untrusted JSON data. No external tools are given to the model.
6. Groq produces structured proposed claims, each referencing evidence IDs. The application resolves those IDs against the selected passages and completed MySQL filings, checks original SEC source metadata and excludes unsupported claims from both the answer and key findings.

## API examples

Run the server with local AI explicitly enabled and bind it to loopback:

```powershell
$env:AI_ENABLED = "true"
..\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --no-access-log
```

| Endpoint | Example body or behavior |
| --- | --- |
| POST /api/indexing/filings/{filing_id} | Indexes one completed filing |
| GET /api/indexing/status | Lists collection, provider, model, dimension and indexed filings |
| POST /api/search | `{"query":"Supply chain risks","ticker":"AAPL","fiscal_year":2026,"retrieval_mode":"hybrid","top_k":5}` |
| POST /api/rag/query | `{"question":"What are Apple's major business risk factors?","ticker":"AAPL","fiscal_year":2026}` |

Search and research accept ticker, company_cik, fiscal_year, form_type, section, accession_number and period_end. Semantic, keyword and hybrid modes are available. Keyword retrieval can operate on a compatible indexed collection without a live model request.

### Testing

```powershell
..\.venv\Scripts\python.exe -m pytest -q
$env:RUN_MYSQL_INTEGRATION = "1"
..\.venv\Scripts\python.exe -m pytest -q
Remove-Item Env:RUN_MYSQL_INTEGRATION
```

The tests use isolated temporary Chroma directories, deterministic test embeddings, mock LLM responses and disposable databases. The additional MySQL checks are read-only against the migrated development database.

### Verified development results (December 19, 2026)

- The final automated suite completed with 81 passed, 0 failed and 0 skipped, including both live read-only MySQL checks. Chroma's Windows compatibility engine reports legacy configuration deprecation warnings.
- The active `finsight-financial-v1` collection reopened with 168 vector IDs, all unique, for Apple accession `0000320193-26-000026`. The embedding dimension is 3,072.
- Repeated indexing returned 168 skipped, 0 new, 0 updated, 0 failed. A temporary provider failure during initial indexing was resolved by resuming at a conservative free-tier pace; existing vectors were preserved.
- Semantic retrieval for major risk factors returned five risk-evidence passages. Keyword retrieval for business operations returned five business passages. Hybrid retrieval for supply-chain risks returned five ranked evidence passages.
- Filters for Microsoft 2026 and Apple 2025 returned zero evidence, demonstrating company and reporting-year isolation. The root, health, readiness and indexing status endpoints returned HTTP 200.
- Two bounded live Groq RAG calls returned HTTP 200 and completed status (eight claims and five citations each). The second, about Apple’s supply-chain risks, passed a direct check that every retained claim referenced a returned citation and every citation pointed to the persisted [Apple 2026 annual filing](https://www.sec.gov/Archives/edgar/data/320193/000032019326000026/aapl-20260926.htm).
- The live API request for Apple's exact 2050 revenue returned HTTP 200 with `insufficient_evidence`, no claims, no citations and no generation model invocation.
- The optional Hugging Face provider was verified for lazy loading and missing-local-model handling. Its actual model weights were not installed or downloaded during this implementation.

The citation validator confirms that every retained claim has known evidence IDs and trusted matching filing metadata. This does not establish that the passages prove every generated proposition, so advanced claim verification remains future work. The historical-filing RAG also declines exact future financial forecasts before invoking a generation model. The optional local Hugging Face provider requires the user to supply its model and dependencies.
