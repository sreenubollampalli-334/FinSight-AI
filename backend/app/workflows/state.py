from typing import Annotated, TypedDict

from app.schemas.financial import CalculationResult, ComparisonMetric, FinancialFact
from app.schemas.rag import Evidence
from app.schemas.reports import ResearchReport
from app.schemas.research import ExecutionEvent, ResearchPlan, RetrievalTask, ToolResult, ToolTask, ResearchIntent
from app.schemas.verification import ResearchCitation, ResearchClaim, VerificationResult
from app.workflows.reducers import (
    merge_calculations, merge_evidence, merge_facts, merge_queries, merge_tool_results, merge_verifications, unique_strings,
)


class ResearchState(TypedDict, total=False):
    research_id: str
    question: str
    normalized_question: str
    memory_clarification: str | None
    user_filters: dict
    research_intent: ResearchIntent
    companies: list[str]
    fiscal_years: list[int]
    research_plan: ResearchPlan
    required_metrics: list[ComparisonMetric]
    available_filings: dict[str, list[dict]]
    xbrl_available: dict[str, bool]
    retrieval_queries: Annotated[list[RetrievalTask], merge_queries]
    executed_query_ids: Annotated[list[str], unique_strings]
    retrieval_exhausted: bool
    retrieval_plan_truncated: bool
    drafted_evidence_ids: Annotated[list[str], unique_strings]
    tool_tasks: list[ToolTask]
    retry_tool_ids: list[str]
    retrieved_evidence: Annotated[list[Evidence], merge_evidence]
    financial_facts: Annotated[list[FinancialFact], merge_facts]
    calculated_metrics: Annotated[list[CalculationResult], merge_calculations]
    tool_results: Annotated[list[ToolResult], merge_tool_results]
    claims: list[ResearchClaim]
    verified_claims: list[ResearchClaim]
    rejected_claims: list[ResearchClaim]
    citations: list[ResearchCitation]
    verification_results: Annotated[list[VerificationResult], merge_verifications]
    retry_count: int
    model_id: str | None
    model_call_count: int
    tool_call_count: int
    execution_events: list[ExecutionEvent]
    errors: Annotated[list[str], unique_strings]
    warnings: Annotated[list[str], unique_strings]
    limitations: Annotated[list[str], unique_strings]
    final_report: ResearchReport
    status: str
