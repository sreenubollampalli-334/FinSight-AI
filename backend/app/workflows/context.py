from collections.abc import Callable
from datetime import datetime, timezone
from threading import Lock
from time import monotonic

from app.config import Settings
from app.core.exceptions import AppError
from app.core.execution_deadline import deadline_scope
from app.llm.factory import create_llm
from app.rag.dependencies import get_ai_service
from app.rag.embeddings import create_embeddings
from app.rag.hybrid_search import HybridSearch
from app.schemas.research import ExecutionEvent, ExecutionStats
from app.services.financial_service import get_financial_service
from app.tools.financial_tools import build_financial_tools


class BudgetedEmbeddings:
    def __init__(self, context, provider):
        self.context = context
        self.provider = provider
        self.provider_id = provider.provider_id
        self.model_id = provider.model_id

    def embed_query(self, text: str):
        self.context.reserve_model("embedding")
        return self.provider.embed_query(text)


class RunContext:
    """Per-execution dependencies and counters, kept outside LangGraph's state."""

    def __init__(self, settings: Settings, session_factory, *, financial=None, llm=None, search=None,
                 documents=None, tools=None, event_sink: Callable | None = None):
        self.settings = settings
        self.session_factory = session_factory
        self.financial = financial or get_financial_service()
        self.llm = llm
        self._search = search
        self._documents = documents
        self._tools = tools
        self.event_sink = event_sink
        self.cancelled = lambda: False
        self.started = monotonic()
        self.lock = Lock()
        self.model_calls = self.llm_calls = self.embedding_calls = self.tool_calls = self.retrievals = 0
        self.model_id = None
        self.events: list[ExecutionEvent] = []
        self.resolvers = {}

    def remaining(self) -> float:
        if self.cancelled():
            raise AppError(409, "RESEARCH_CANCELLED", "Research cancellation was requested")
        remaining = self.settings.max_research_seconds - (monotonic() - self.started)
        if remaining <= 0:
            raise AppError(504, "RESEARCH_TIMEOUT", "Research execution deadline was reached")
        return remaining

    def reserve_model(self, kind: str) -> None:
        with self.lock:
            self.remaining()
            if self.model_calls >= self.settings.max_model_calls:
                raise AppError(429, "RESEARCH_MODEL_LIMIT", "Research model-call budget was exhausted")
            self.model_calls += 1
            if kind == "embedding":
                self.embedding_calls += 1
            else:
                self.llm_calls += 1

    def generate(self, messages, schema):
        from pydantic import ValidationError
        import json
        # One byte per estimated token is conservative for text and avoids a tokenizer dependency.
        length = sum(len(message.encode("utf-8")) for _, message in messages)
        length += len(json.dumps(schema.model_json_schema()).encode("utf-8"))
        if length > self.settings.max_research_context_tokens:
            raise AppError(422, "RESEARCH_CONTEXT_LIMIT", "Research context budget was exceeded")
        self.reserve_model("llm")
        # No hidden provider retries inside graph executions. Every generation attempt is counted.
        provider = self.llm or create_llm(self.settings.model_copy(update={
            "ai_retry_limit": 0, "ai_timeout_seconds": min(self.remaining(), self.settings.ai_timeout_seconds),
        }))
        self.model_id = provider.model_id
        try:
            with deadline_scope(self.started + self.settings.max_research_seconds, self.cancelled):
                return schema.model_validate(provider.generate(messages, schema))
        except ValidationError:
            raise AppError(502, "RESEARCH_INVALID_MODEL_RESPONSE", "Invalid structured research output") from None

    def documents(self):
        self.remaining()
        if self._documents is None:
            self._documents = [record.metadata for record in get_ai_service().store.records()]
        return self._documents

    def search_service(self):
        self.remaining()
        with self.lock:
            if self._search is None:
                settings = self.settings.model_copy(update={
                    "ai_retry_limit": 0, "ai_timeout_seconds": min(self.remaining(), self.settings.ai_timeout_seconds),
                })
                provider = BudgetedEmbeddings(self, create_embeddings(settings))
                shared = get_ai_service()
                self._search = HybridSearch(settings, shared.store, provider, keyword=shared.search.keyword)
            return self._search

    def retrieve(self, request):
        with self.lock:
            self.remaining()
            if self.retrievals >= self.settings.max_retrieval_queries:
                raise AppError(429, "RESEARCH_RETRIEVAL_LIMIT", "Research retrieval-query budget was exhausted")
            self.retrievals += 1
        with deadline_scope(self.started + self.settings.max_research_seconds, self.cancelled):
            return self.search_service().search(request)

    def invoke_tool(self, name: str, arguments: dict) -> dict:
        if self._tools is None:
            self._tools = {tool.name: tool for tool in build_financial_tools(self.financial)}
        tool = self._tools.get(name)
        if tool is None:
            raise AppError(422, "RESEARCH_INVALID_TOOL", "Unknown financial research tool")
        try:
            validated = tool.args_schema.model_validate(arguments)
        except Exception:
            raise AppError(422, "RESEARCH_INVALID_TOOL_ARGUMENTS", "Invalid financial tool arguments") from None
        with self.lock:
            self.remaining()
            if self.tool_calls >= self.settings.max_tool_calls:
                raise AppError(429, "RESEARCH_TOOL_LIMIT", "Research financial-tool budget was exhausted")
            self.tool_calls += 1
        with deadline_scope(self.started + self.settings.max_research_seconds, self.cancelled):
            result = tool.invoke(validated.model_dump())
        self.event("financial", "financial_tool_completed")
        return result

    def resolve_fact(self, fact, as_of):
        self.remaining()
        key = (fact.ticker, as_of)
        if key not in self.resolvers:
            with self.session_factory() as db, deadline_scope(self.started + self.settings.max_research_seconds, self.cancelled):
                self.resolvers[key] = self.financial.resolver(fact.ticker, fact.fiscal_year, fact.fiscal_period, as_of, db)
        return self.resolvers[key].resolve(fact.metric, fact.fiscal_year, fact.fiscal_period)

    def statistics(self, state=None) -> ExecutionStats:
        state = state or {}
        return ExecutionStats(
            model_call_count=self.model_calls, llm_call_count=self.llm_calls, embedding_call_count=self.embedding_calls,
            tool_call_count=self.tool_calls, retrieval_count=self.retrievals,
            evidence_count=len(state.get("retrieved_evidence", [])), retry_count=state.get("retry_count", 0),
            supported_claim_count=len(state.get("verified_claims", [])), rejected_claim_count=len(state.get("rejected_claims", [])),
            duration_ms=int((monotonic() - self.started) * 1000),
        )

    def event(self, agent: str, event_type: str, state=None, duration=None, error=None):
        event = ExecutionEvent(sequence=len(self.events), event_type=event_type, agent_name=agent,
            timestamp=datetime.now(timezone.utc), duration_ms=duration, statistics=self.statistics(state), error_code=error)
        self.events.append(event)
        if self.event_sink:
            self.event_sink(event)
