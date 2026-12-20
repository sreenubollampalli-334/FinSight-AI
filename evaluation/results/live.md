# Live evaluation

Date: 2026-12-20T06:07:52.968752+00:00

Dataset 1.0.0; revision 1796afd5e6ef9942b09bc6ac3c3899287996a070

- **eligible** — 16
- **executed** — 16
- **outcomes** — {'passed': 14, 'failed': 0, 'skipped': 84, 'unexecuted': 0, 'provider_blocked': 1, 'review_required': 1}
- **task success** — 1.0
- **coverage** — 1.0
- **routing accuracy** — 1.0
- **financial expected** — 16
- **financial correct** — 16
- **financial accuracy** — 1.0
- **citation validity** — 1.0
- **claim evidence coverage** — 1.0
- **labeled claim support** — None
- **unsupported rejection** — None
- **partial rate** — 0.0
- **failure rate** — 0.0625
- **latency ms** — {'mean': 1678.8, 'median': 422.0}
- **statistics mean** — {'model_call_count': 0.375, 'llm_call_count': 0.25, 'embedding_call_count': 0.125, 'tool_call_count': 0.875, 'retrieval_count': 0.125, 'retry_count': 0}
- **retrieval** — {'semantic': {'known_positive_hit': 1, 'known_positive_mrr': 1.0}, 'keyword': {'known_positive_hit': 1, 'known_positive_mrr': 0.8333}, 'hybrid': {'known_positive_hit': 1, 'known_positive_mrr': 0.8333}}
- **baseline comparison** — {'sample_size': 10, 'single_success': 1.0, 'multi_success': 1.0, 'single_median_ms': 110.0, 'multi_median_ms': 406.0}

## Failure analysis
- FSA-053: review_required; []; failed checks []
- FSA-054: provider_blocked; ['GROQ_RATE_LIMIT']; failed checks ['status']

## Limitations
- Synthetic fixtures measure orchestration and numeric handling, not LLM quality.
- Live qualitative quality is marked review_required unless independently judged.
- Numeric absolute tolerance 1e-8 in the stated unit. Latency reflects local sequential execution.
