# Offline evaluation

Date: 2026-12-20T06:00:08.526702+00:00

Dataset 1.0.0; revision 1796afd5e6ef9942b09bc6ac3c3899287996a070

- **eligible** — 84
- **executed** — 84
- **outcomes** — {'passed': 84, 'failed': 0, 'skipped': 16, 'unexecuted': 0, 'provider_blocked': 0, 'review_required': 0}
- **task success** — 1.0
- **coverage** — 1.0
- **routing accuracy** — 1.0
- **financial expected** — 95
- **financial correct** — 95
- **financial accuracy** — 1.0
- **citation validity** — 1.0
- **claim evidence coverage** — 1.0
- **labeled claim support** — 1.0
- **unsupported rejection** — 1.0
- **partial rate** — 0.0
- **failure rate** — 0.0119
- **latency ms** — {'mean': 175.0, 'median': 101.5}
- **statistics mean** — {'model_call_count': 0.583, 'llm_call_count': 0.369, 'embedding_call_count': 0.214, 'tool_call_count': 0.75, 'retrieval_count': 0.214, 'retry_count': 0.024}
- **retrieval** — {'semantic': {'hit': 1, 'precision': 0.3333, 'recall': 1.0, 'mrr': 1.0, 'ndcg': 1.0}, 'keyword': {'hit': 1, 'precision': 0.3333, 'recall': 1.0, 'mrr': 1.0, 'ndcg': 1.0}, 'hybrid': {'hit': 1, 'precision': 0.3333, 'recall': 1.0, 'mrr': 1.0, 'ndcg': 1.0}}
- **baseline comparison** — {'sample_size': 22, 'single_success': 1.0, 'multi_success': 1.0, 'single_median_ms': 195.0, 'multi_median_ms': 281.0}

## Failure analysis


## Limitations
- Synthetic fixtures measure orchestration and numeric handling, not LLM quality.
- Live qualitative quality is marked review_required unless independently judged.
- Numeric absolute tolerance 1e-8 in the stated unit. Latency reflects local sequential execution.
