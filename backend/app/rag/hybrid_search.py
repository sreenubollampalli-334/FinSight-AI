from app.config import Settings
from app.core.exceptions import AppError
from app.rag.embeddings import EmbeddingProvider
from app.rag.keyword_search import KeywordSearch
from app.rag.query_processor import process_query
from app.rag.semantic_search import semantic_search
from app.rag.vector_store import VectorRecord, VectorStore
from app.schemas.rag import Evidence, SearchRequest, SearchResponse


def reciprocal_rank_fusion(rankings: list[list[str]], k: int) -> list[tuple[str, float]]:
    scores = {}
    for ranking in rankings:
        for rank, chunk_id in enumerate(dict.fromkeys(ranking), start=1):
            scores[chunk_id] = scores.get(chunk_id, 0.0) + 1 / (k + rank)
    return sorted(scores.items(), key=lambda item: (-item[1], item[0]))


def to_evidence(record: VectorRecord, rank: int, **scores) -> Evidence:
    return Evidence(
        evidence_id="E-" + record.chunk_id[:20],
        chunk_id=record.chunk_id, text=record.text, rank=rank,
        **record.metadata, **scores,
    )


class HybridSearch:
    def __init__(self, settings: Settings, store: VectorStore, provider: EmbeddingProvider, keyword: KeywordSearch | None = None):
        self.settings = settings
        self.store = store
        self.provider = provider
        self.keyword = keyword if keyword is not None else KeywordSearch(store)

    def search(self, request: SearchRequest) -> SearchResponse:
        processed = process_query(request.query, request)
        response = SearchResponse(
            query=request.query, retrieval_mode=request.retrieval_mode,
            filters=processed.filters, status="insufficient_evidence", evidence=[],
        )
        if processed.clarification:
            response.status = "clarification_required"
            response.message = processed.clarification
            return response
        records = self.keyword.matching(processed.filters)
        if not records:
            response.message = "No indexed evidence matches the requested filters."
            return response
        periods = {(record.metadata.get("fiscal_year"), record.metadata.get("period_end")) for record in records}
        if len(periods) > 1:
            response.status = "clarification_required"
            response.message = "Multiple reporting periods match. Specify a fiscal year, form, period end or accession."
            return response
        limit = request.top_k or self.settings.retrieval_top_k
        candidates = self.settings.retrieval_candidate_k
        if limit > candidates:
            raise AppError(422, "RETRIEVAL_LIMIT_INVALID", "Top-k cannot exceed the configured candidate limit")
        semantic = semantic_search(self.store, self.provider, request.query, processed.filters, candidates) if request.retrieval_mode != "keyword" else []
        keyword = self.keyword.search(request.query, processed.filters, candidates) if request.retrieval_mode != "semantic" else []
        if request.retrieval_mode == "semantic":
            evidence = [to_evidence(record, rank, distance=score) for rank, (record, score) in enumerate(semantic[:limit], 1)]
        elif request.retrieval_mode == "keyword":
            evidence = [to_evidence(record, rank, keyword_score=score) for rank, (record, score) in enumerate(keyword[:limit], 1)]
        else:
            records_by_id = {record.chunk_id: record for record, _ in semantic + keyword}
            distances = {record.chunk_id: score for record, score in semantic}
            keyword_scores = {record.chunk_id: score for record, score in keyword}
            fused = reciprocal_rank_fusion([
                [record.chunk_id for record, _ in semantic], [record.chunk_id for record, _ in keyword],
            ], self.settings.rrf_k)
            evidence = [
                to_evidence(records_by_id[chunk_id], rank, rrf_score=score,
                            distance=distances.get(chunk_id), keyword_score=keyword_scores.get(chunk_id))
                for rank, (chunk_id, score) in enumerate(fused[:limit], 1)
            ]
        response.evidence = evidence
        response.status = "completed" if evidence else "insufficient_evidence"
        response.message = None if evidence else "No passages matched the query."
        return response
