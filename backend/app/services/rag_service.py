from datetime import datetime, timezone
import re

from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.config import Settings
from app.core.exceptions import AppError
from app.llm.base import LLMProvider
from app.llm.factory import create_llm
from app.prompts.financial_research import build_prompt
from app.rag.citations import validate_citations
from app.rag.hybrid_search import HybridSearch
from app.rag.query_processor import process_query
from app.schemas.rag import DraftAnswer, RagRequest, RagResponse, RetrievalFilters, SearchRequest
from app.financial.metrics import CalculatedMetric, FinancialMetric
from app.financial.question_routing import numerical_metrics
from app.services.financial_service import FinancialService, get_financial_service


class RagService:
    def __init__(self, settings: Settings, retrieval: HybridSearch, llm: LLMProvider | None = None,
                 financial_service: FinancialService | None = None):
        self.settings = settings
        self.retrieval = retrieval
        self.llm = llm
        self.financial_service = financial_service

    def query(self, db: Session, request: RagRequest) -> RagResponse:
        processed = process_query(request.question, request)
        response = RagResponse(
            question=request.question, ticker=processed.filters.get("ticker"),
            answer="", key_findings=[], claims=[], evidence_references=[], citations=[], limitations=[],
            status="insufficient_evidence", model_id=None, generated_at=datetime.now(timezone.utc),
        )
        # A historical filing does not establish exact financial outcomes in a future year.
        years = [int(year) for year in re.findall(r"\b(?:19|20)\d{2}\b", request.question)]
        if any(year > datetime.now(timezone.utc).year for year in years) and re.search(
            r"\b(will|future|forecast|predict|projection)\b", request.question, re.IGNORECASE
        ):
            response.answer = "The indexed historical filings do not establish exact future financial results."
            response.limitations = ["Future financial outcomes cannot be verified from historical filing evidence."]
            return response
        metrics = numerical_metrics(request.question)
        if metrics:
            return self._financial_query(db, request, response, processed, metrics)
        search = self.retrieval.search(SearchRequest(
            query=request.question, retrieval_mode=request.retrieval_mode, top_k=request.top_k,
            **request.model_dump(include=set(RetrievalFilters.model_fields), exclude_none=True),
        ))
        response.ticker = search.filters.get("ticker") or (search.evidence[0].ticker if search.evidence else None)
        if search.status != "completed":
            response.status = search.status
            response.answer = search.message or "No supporting financial evidence was found."
            response.limitations = [response.answer]
            return response
        messages, selected = build_prompt(request.question, search.evidence, self.settings.rag_context_chars)
        if not selected:
            response.answer = "No evidence could fit within the configured context budget."
            response.limitations = [response.answer]
            return response
        llm = self.llm or create_llm(self.settings)
        try:
            draft = DraftAnswer.model_validate(llm.generate(messages, DraftAnswer))
        except ValidationError:
            raise AppError(502, "LLM_INVALID_RESPONSE", "AI provider returned invalid structured data") from None
        response.model_id = llm.model_id
        if draft.status == "insufficient_evidence":
            response.answer = "The retrieved evidence does not establish an answer to the question."
            response.limitations = ["The model identified an evidence gap."]
            return response
        claims, citations = validate_citations(db, draft.claims, selected)
        if not claims:
            response.answer = "No proposed claims had validated filing citations."
            response.limitations = ["Unsupported claims were excluded."]
            return response
        response.status = "partial" if draft.status == "partial" or len(claims) != len(draft.claims) else "completed"
        response.claims = claims
        response.citations = citations
        response.evidence_references = [citation.evidence_id for citation in citations]
        response.key_findings = [claim.text for claim in claims]
        response.answer = "\n\n".join(
            ("Interpretation: " if claim.kind == "interpretation" else "") + claim.text + " " +
            " ".join(f"[{identifier}]" for identifier in claim.evidence_ids)
            for claim in claims
        )
        response.limitations = ["Citation references are validated against stored filings; factual entailment still requires review."]
        if response.status == "partial":
            response.limitations.append("Some requested information or proposed claims lacked validated evidence.")
        return response

    def _financial_query(self, db, request, response, processed, metrics):
        filters = processed.filters
        year, ticker = filters.get("fiscal_year"), filters.get("ticker")
        if processed.clarification or year is None or ticker is None:
            response.status = "clarification_required"
            response.answer = processed.clarification or "Specify a company and fiscal year for the numerical question."
            return response
        if request.section and request.section.casefold() != "financial statements":
            response.status = "clarification_required"
            response.answer = "Structured XBRL values are not filtered to that document section."
            return response
        period = "FY"
        form = filters.get("form_type")
        quarter = re.search(r"\bQ([1-3])\b", request.question, re.IGNORECASE)
        if form == "10-K" and quarter:
            response.status = "clarification_required"
            response.answer = "The annual form filter and quarterly question conflict; select the intended reporting period."
            return response
        if form == "10-Q" or quarter:
            if quarter and not any(isinstance(metric, CalculatedMetric) for metric in metrics):
                period = "Q" + quarter.group(1)
            else:
                response.status = "clarification_required"
                response.answer = "Specify Q1, Q2 or Q3 for direct quarterly facts; the financial calculations use annual periods."
                return response
        financial = self.financial_service or get_financial_service()
        resolver = financial.resolver(ticker, year, period, db=db)
        reporting_period, _ = resolver.period(year, period)
        if filters.get("period_end") and (reporting_period is None or reporting_period.period_end.isoformat() != filters["period_end"]):
            response.answer = "No verified financial data matches the requested reporting period."
            return response
        findings = []
        financial_results = []
        for metric in metrics:
            if isinstance(metric, FinancialMetric):
                result = resolver.resolve(metric, year, period)
                fact = result.fact
                value, unit = (fact.value, fact.unit) if fact else (None, None)
                sources = [fact.citation()] if fact else []
            else:
                result = financial.calculate_from_resolver(resolver, metric, year)
                value, unit, sources = result.value, result.unit, result.source_citations
            if filters.get("accession_number") and (not sources or any(
                cite.accession_number != filters["accession_number"] for cite in sources
            )):
                continue
            financial_results.append(result)
            if value is not None and result.status == "completed":
                display = f"{value:.4f}" if unit in {"%", "ratio"} else f"{value:,f}"
                citations = ", ".join(dict.fromkeys(cite.accession_number for cite in sources))
                findings.append(f"{ticker} {period} {year} {metric.value.replace('_', ' ')}: {display} {unit} "
                                f"(period ended {reporting_period.period_end}; SEC accession {citations}).")
        response.financial_evidence = financial_results
        response.key_findings = findings
        response.ticker = ticker
        if not findings:
            response.answer = "Verified financial data is insufficient for the requested metric and filters."
            response.limitations = ["Missing or incompatible inputs were not estimated."]
            return response
        response.status = "completed" if len(findings) == len(metrics) else "partial"
        response.answer = "\n\n".join(findings)
        response.limitations = ["Values come from deterministic SEC XBRL tools; ratios are rounded only in this display."]
        if response.status == "partial":
            response.limitations.append("Some requested financial facts or inputs were unavailable.")
        return response
