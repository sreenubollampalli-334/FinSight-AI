from contextlib import contextmanager
import sqlite3
from time import monotonic

from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer

# Only known schema and enum constructors can be restored from local checkpoints.
ALLOWED_TYPES = {
    "app.financial.metrics": ["FinancialMetric", "CalculatedMetric"],
    "app.models.enums": ["FormType"],
    "app.schemas.financial": ["ReportingPeriod", "FinancialCitation", "FinancialFact", "CalculationResult",
                              "ComparisonValue", "ComparisonEntry", "TrendPoint"],
    "app.schemas.rag": ["Evidence"],
    "app.schemas.research": ["ResearchPlan", "RetrievalTask", "ToolTask", "ToolResult", "ExecutionEvent", "ExecutionStats"],
    "app.schemas.verification": ["NumericValue", "ResearchClaim", "VerificationResult", "ResearchCitation"],
    "app.schemas.reports": ["ReportPeriod", "ResearchReport"],
}
SERIALIZER = JsonPlusSerializer(allowed_msgpack_modules=[
    (module, name) for module, names in ALLOWED_TYPES.items() for name in names
])


@contextmanager
def checkpoint_store(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(path, timeout=15, check_same_thread=False)
    try:
        connection.execute("PRAGMA busy_timeout=15000")
        saver = SqliteSaver(connection, serde=SERIALIZER)
        yield saver
    finally:
        connection.close()


def checkpoint_config(thread_id):
    return {"configurable": {"thread_id": thread_id}}


def restore_report_only(graph, thread_id, ctx):
    """Continue at a pending deterministic report node, never re-run external calls."""
    from app.core.exceptions import AppError
    config = checkpoint_config(thread_id)
    snapshot = graph.get_state(config)
    if tuple(snapshot.next) != ("report",):
        raise AppError(409, "CHECKPOINT_UNSAFE_RESUME", "Only a pending report node can be continued")
    prior = snapshot.values.get("execution_events", [])
    if prior:
        stats = prior[-1].statistics
        ctx.events = list(prior)
        ctx.model_calls = stats.model_call_count
        ctx.llm_calls = stats.llm_call_count
        ctx.embedding_calls = stats.embedding_call_count
        ctx.tool_calls = stats.tool_call_count
        ctx.retrievals = stats.retrieval_count
        ctx.started = monotonic() - stats.duration_ms / 1000
    ctx.model_id = snapshot.values.get("model_id")
    return graph.invoke(None, config=config)
