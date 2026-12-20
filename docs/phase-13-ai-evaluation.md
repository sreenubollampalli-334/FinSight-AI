# Phase 13 — AI evaluation

## Scope and evidence

Dataset version 1.0.0 includes 100 cases with independent expected values and explicit synthetic or SEC-backed operating modes. The [evaluation guide](../evaluation/README.md) documents the ground truth, commands, formulas, limitations and result schemas. The results below were recorded on December 20, 2026.

| Outcome | Offline fixtures | Limited live |
| --- | ---: | ---: |
| Eligible and executed | 84 | 16 |
| Passed | 84 | 14 |
| Failed evaluation assertions | 0 | 0 |
| Blocked by provider quota | 0 | 1 |
| Requires qualitative review | 0 | 1 |
| Mode-skipped | 16 | 84 |
| Numeric assertions correct | 95/95 | 16/16 |
| Routing accuracy | 100% | 100% |
| Structurally valid citations | 100% | 100% |
| Claim citation coverage | 100% | 100% |
| Mean / median elapsed ms | 175.0 / 101.5 | 1678.8 / 422.0 |

The 100 unique cases were all attempted across modes. Overall 98 passed, one was provider-blocked and one requires independent qualitative review. Completion among eligible live cases was 14/16 verified (87.5%). The structurally completed qualitative case also produced a completed report. Among scored cases, success was 14/14. Eight supplementary financial edge cases passed. Offline labeled claim support and unsupported-claim rejection were 100% on synthetic labels. One expected failure report was safely produced in the offline robustness suite. The live failure rate was 1/16, due to Groq rate limiting.

A second offline verification after the evaluation runner's final deadline and error-classification changes again passed 84/84, with 95/95 numeric assertions. Its mean and median latency were 192.9 and 109.5 ms. Checked-in result files preserve the original measured run shown in the table.

## Retrieval quality

The synthetic corpus contained 36 manually labeled records. Twelve queries were evaluated in each of the three modes, plus an absent-year check per mode. Each scored mode attained hit, recall, reciprocal rank and nDCG at three of 1.0 and precision at three of 0.3333 with one labeled positive per query. The synthetic topics have deliberately clear labels.

Three live Apple queries used known positive excerpts with no exhaustive corpus relevance labeling.

| Mode | Known-positive hit@5 | Mean reciprocal rank@5 |
| --- | ---: | ---: |
| Semantic | 1.0 | 1.0 |
| Keyword | 1.0 | 0.8333 |
| Hybrid | 1.0 | 0.8333 |

The live sample cannot establish a reliable ranking advantage. Live precision, recall and nDCG remain unmeasured because the relevance set is incomplete.

## Baseline comparison and execution cost

The existing single-agent RAG service and multi-agent graph both scored 22/22 on the shared synthetic subset, with medians of 195 ms and 281 ms respectively. For the ten common live deterministic numeric cases, both scored 10/10, with median 110 ms and 406 ms respectively. These samples show the measured orchestration overhead. Live qualitative baseline equivalence and comparative model quality remain unverified.

| Mean per attempted research case | Offline (fixtures) | Live |
| --- | ---: | ---: |
| All model calls | 0.583 | 0.375 |
| LLM calls | 0.369 | 0.25 |
| Embedding calls | 0.214 | 0.125 |
| Financial/tool calls | 0.75 | 0.875 |
| Retrieval calls | 0.214 | 0.125 |
| Retries | 0.024 | 0 |

Live evaluation consumed four Groq requests and eight embedding requests in total, including the retrieval-only cases. The explicit limits were four and twelve. FSA-053 completed with five claims linked to two validated citations in 12.625 seconds. The human factual-support score is pending. FSA-054 returned a failed report with `GROQ_RATE_LIMIT` after 7.296 seconds; no unsupported claims survived verification. No additional model retries were enabled. Calls used configured free-tier accounts.

## Raw evidence

- [Offline JSON](../evaluation/results/offline.json), [CSV](../evaluation/results/offline.csv), [summary](../evaluation/results/offline.md)
- [Live JSON](../evaluation/results/live.json), [CSV](../evaluation/results/live.csv), [summary](../evaluation/results/live.md)
- [Calculation edge cases](../evaluation/results/financial-edge-cases.json)
- [Company and database coverage](../evaluation/results/coverage.json)
- [Retrieval cache benchmark](../evaluation/results/cache-benchmark.json)

The results demonstrate local calculation correctness and bounded orchestration behavior for the tested cases. Wider qualitative coverage, human claim-support review, a larger independently labeled corpus and repeated live runs remain necessary to establish external model quality.

### Independent Apple browser report review

A separate genuine browser run asked about Apple's major business and supply-chain risks. Its two verified claims were manually compared with their cited FY2026 10-K risk-factor excerpts, accession `0000320193-26-000026`, period ending September 26, 2026.

| Claim subject | Citation ID | Manual assessment |
| --- | --- | --- |
| Geopolitical tensions, tariff restrictions, critical component sourcing, cost and availability | `E-8cbec0394f52e2f977d4` | Supported by the passage's disclosure of concentrated international supply chains, critical components, raw materials and trade restrictions. |
| Natural disasters, extreme weather, accidents, cyber incidents, labor disputes and public health disruption | `E-55f571c034f98298df60` | Supported by the passage's disclosure of disruptions to operations, suppliers, manufacturing, delivery and services. |

Both claims were supported by inspection of the cited public filing excerpts. This 2/2 result applies to the separate browser report; FSA-053's five claims still require review because its report was generated in the standalone evaluation without persisted claim text. [Source SEC filing](https://www.sec.gov/Archives/edgar/data/320193/000032019326000026/aapl-20260926.htm).
