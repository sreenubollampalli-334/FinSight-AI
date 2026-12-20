# FinSight evaluation

Run from the repository root with the existing Python 3.12 virtual environment.

```powershell
.\.venv\Scripts\python.exe -m evaluation.run_evaluation --mode offline
.\.venv\Scripts\python.exe -m evaluation.edge_cases
.\.venv\Scripts\python.exe -m evaluation.benchmark
.\.venv\Scripts\python.exe -m evaluation.coverage
```

The offline run uses a disposable SQLite database, Chroma collection, synthetic financial facts, manually defined semantic vectors and deterministic model responses. It requires no credentials, SEC network access or live model calls. The coverage command reads the configured MySQL database and active Chroma collection.

With free-tier provider credentials and cached SEC facts configured privately, the live run can be enabled explicitly. The following bounds are request counts; provider tokens and account quotas still apply. The deadline is checked between operations and a request already in progress can finish under its own timeout.

```powershell
.\.venv\Scripts\python.exe -m evaluation.run_evaluation --mode live --max-cases 16 --max-model-calls 4 --max-embedding-requests 12 --max-seconds 240
```

Use `--category`, `--max-cases`, `--max-seconds` and `--output` to select cases, set budgets and preserve runs in separate output locations. Default live model and embedding budgets are zero. The live comparison only uses deterministic numeric cases; qualitative cases with structurally valid outputs require independent review.

## Dataset and methodology

Version 1.0.0 includes 100 cases with stable IDs and expected intent, company, fiscal scope, status and financial evidence where applicable. Counts are 20 metrics, 20 calculations, 15 qualitative, 15 comparisons, 10 trend, 10 follow-up and 10 robustness. Eight additional calculation edge cases and separately labeled retrieval cases supplement the main dataset.

- `datasets/financial_research_cases.json` contains 84 explicitly synthetic cases and 16 live cases. `datasets/build.py` documents the independent Decimal-based expected-value construction and SEC fact inputs. Live numeric values were checked against cached public SEC companyfacts for Apple FY2026, accession `0000320193-26-000026`, and Microsoft FY2026, accession `0001193125-26-323660`. Values specify unit, period and source accession.
- `datasets/financial_calculation_cases.json` covers zero and negative denominators, missing inputs, signed capex, incompatible currencies, quarterly calculations, rounding and historical cutoff.
- `datasets/retrieval_cases.json` records manually inspected positive Apple passages. The labels are incomplete for the live corpus so hit and reciprocal rank of known positives are reported. The synthetic corpus is fully labeled and supports precision, recall, MRR and nDCG at three.
- `evaluators.py` checks exact source metadata, Decimal values with absolute tolerance `1e-8`, valid references, coverage, labeled claim support, correct rejection, and ranking. Human factual assessment is tracked separately from valid citation structure.
- `run_evaluation.py` uses the existing LangGraph workflow, financial service, conversation-resolution logic, RAG baseline, and retrieval modes. The baseline compares only the common supported task subset with equivalent fixtures. The harness measures elapsed wall time, call counters, retries, outcomes and error codes.

## Results and interpretation

The timestamped JSON files record mode, dataset version, revision, provider configuration, budgets, per-case details and aggregate outcomes. CSV is for spreadsheet analysis and Markdown for quick review. A checked-in result captures the working-tree implementation at the recorded base revision. Run results are reproducible but local runtime latency varies. A passed expected-error case validates safe behavior; a failed report is tracked separately from a failed evaluation assertion. Mode-skipped cases are excluded from the eligible denominator, while budget-unexecuted and blocked cases are reported explicitly. For live qualitative results, manual review is required before asserting factual-support accuracy.

See [Phase 13](../docs/phase-13-ai-evaluation.md) for the actual results and [Phase 14](../docs/phase-14-finalization.md) for the final implementation report.
