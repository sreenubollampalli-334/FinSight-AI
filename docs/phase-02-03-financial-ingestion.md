# Phases 2 and 3 – SEC EDGAR and financial ingestion

## SEC client

The synchronous HTTPX client uses the SEC ticker mapping, submissions, XBRL company facts and archive HTML endpoints. It validates the URL scheme, host and endpoint path, disallows redirects, and generates archive addresses from the CIK, accession and primary filename discovered from the SEC.

Set `SEC_USER_AGENT` to an application name and real contact email in the local backend environment. The default client rate is four requests per second in one process, below the SEC's published limit of ten per second. Responses are streamed with a 30 MB default decoded size limit and a configurable 20-second HTTP timeout. Transient failures use up to two retries, exponential backoff and Retry-After. A 403 or 404 ends the request immediately. Retry-After delays beyond 30 seconds cause the request to return a safe temporary failure so callers can retry later. JSON metadata is cached locally, and company facts are saved as dated snapshots.

Sources for SEC access and API behavior:

- [SEC EDGAR APIs](https://www.sec.gov/search-filings/edgar-application-programming-interfaces)
- [SEC fair access and declared User-Agent](https://www.sec.gov/search-filings/edgar-search-assistance/accessing-edgar-data)

## Companies and filing metadata

Company seeding is idempotent for the five portfolio companies. The command checks their ticker/CIK pairs against the SEC mapping, including GOOG and GOOGL, when it is reachable. The known identifiers are available as an offline fallback. CIK identifiers are stored zero-padded; GOOG resolves to the GOOGL record.

```powershell
cd backend
..\.venv\Scripts\python.exe -m app.cli seed
..\.venv\Scripts\python.exe -m app.cli facts AAPL
```

The client discovers recent 10-K and 10-Q filings from the submissions JSON. It retains accession, filing date, reporting period, form and primary document. Fiscal year begins unknown because neither the filing date nor reporting period alone establishes the company's fiscal-year designation. The parser reads the inline XBRL DocumentFiscalYearFocus if it is present and consistent. Migration `0002_filing_metadata` permits this unknown value and adds the source document name without removing any existing data.

The current discovery endpoint searches the submissions file's recent filings array. The default returns two matching filings. Each ingestion request processes one specific accession or the latest matching form.

## Ingestion workflow and APIs

From a loopback FastAPI server with `APP_ENV=development` and `INGESTION_ENABLED=true`:

| Method and path | Example |
| --- | --- |
| GET /api/companies | Lists seeded companies |
| GET /api/companies/GOOG | Returns the GOOGL identity |
| GET /api/companies/AAPL/filings | `?form_type=10-K&limit=2` |
| GET /api/documents | `?ticker=AAPL&status=completed` |
| POST /api/documents/ingest | `{"ticker":"AAPL","form_type":"10-K","accession_number":null}` |
| GET /api/ingestion/{job_id} | Returns job status, attempts and error |
| GET /api/documents/{filing_id} | Returns metadata and jobs |

The API returns HTTP 202 and a job identifier. The client can poll the job status. A database company-row lock serializes ingestion requests for the same company and the unique accession constraint protects the filing record. Existing queued, running or completed work is reused where possible. If a job fails, submitting the same accession resets its job to queued and increments the attempt count when processing resumes.

The job moves through queued, running and completed or failed. The filing moves through pending, processing and completed or failed. A job can reach completed only after the raw document, parsed output and chunks are saved. Files are written to temporary paths and atomically replaced, and raw checksums and chunk content hashes are SHA-256.

Two in-process worker slots bound concurrent processing. These background tasks run within the API process, so a process crash can leave an interrupted job in running status. Durable scheduling and interrupted-job recovery are future operational work. A normal caught failure is resumable by resubmitting the filing. Bind to 127.0.0.1 while ingestion is enabled.

## Parsing and chunks

BeautifulSoup with lxml extracts headings, paragraphs, lists and financial tables from HTML, retaining visible inline XBRL values while excluding scripts, styles and hidden markup. Common form item headings identify business, risk factors, MD&A and financial statements. Unidentified content uses the General section. Table rows retain cell delimiters, captions and labels. Tables are emitted separately from prose, with compact header context repeated in oversized-table continuation chunks.

The deterministic splitter uses word and punctuation tokens, a configurable 700-token approximate budget and 100-token overlap. This is an estimate rather than a provider-specific tokenizer. Each chunk stores its stable ID, text, SHA-256 content hash, ticker, CIK, accession, form, filing date, reporting period, fiscal year when verified, section and official source URL.

Storage layouts are:

- `raw/{cik}/{accession}/filing.html`
- `facts/{cik}/{snapshot_date}.json`
- `parsed/{cik}/{accession}/document.json`
- `parsed/{cik}/{accession}/chunks.json`

All generated storage remains local and Git-ignored. The storage resolver rejects path traversal, absolute paths passed as relative filenames, and paths resolving outside the root.

## Verification

Run from `backend/`:

```powershell
..\.venv\Scripts\python.exe -m pytest -q
$env:RUN_MYSQL_INTEGRATION = "1"
..\.venv\Scripts\python.exe -m pytest -q
Remove-Item Env:RUN_MYSQL_INTEGRATION
```

The second command includes two read-only real MySQL tests. Normal unit tests use mocked SEC responses, an illustrative HTML fixture and in-memory SQLite. They cover SEC parsing, throttling and retries, domain validation, storage, parsing, chunk IDs, deduplication, retry behavior and API validation.

Live verification on December 19, 2026:

- MySQL responded to SELECT 1. Alembic upgraded from `0001_backend_foundation` to `0002_filing_metadata`, and the schema check found no pending changes.
- The official SEC ticker mapping matched the five supported identifiers. Five company records were seeded.
- One Apple 10-K, accession `0000320193-26-000026`, was ingested successfully. Its filing date was November 3, 2026, reporting period September 26, 2026, and the inline XBRL fiscal year was 2026.
- The raw HTML, parsed document and chunks existed locally, and the raw SHA-256 checksum matched MySQL.
- The document generated 168 distinct chunks, including 64 table chunks. Every chunk's company, accession, fiscal year, source URL and content hash checked successfully.
- Repeating ingestion returned the same completed job, retaining one filing, one job and one processing attempt.
- An Apple XBRL facts snapshot was downloaded and saved locally.
- All 53 tests passed, including the two real MySQL tests.

Known limitations include variations in filing HTML and section labels, complex merged or nested table layout, approximate token counts, recent-history-only discovery, and transient in-process jobs. For a later analysis workflow, verify important table values directly against the stored original filing and its official source.
