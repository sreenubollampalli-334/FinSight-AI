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


class RagService:
    def __init__(self, settings: Settings, retrieval: HybridSearch, llm: LLMProvider | None = None):
        self.settings = settings
        self.retrieval = retrieval
        self.llm = llm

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
            r"\b(will|future|forecast|predict|exact|projection)\b", request.question, re.IGNORECASE
        ):
            response.answer = "The indexed historical filings do not establish exact future financial results."
            response.limitations = ["Future financial outcomes cannot be verified from historical filing evidence."]
            return response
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
