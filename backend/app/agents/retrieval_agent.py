from concurrent.futures import ThreadPoolExecutor
from datetime import date

from app.core.exceptions import AppError
from app.schemas.rag import SearchRequest
from app.schemas.research import ResearchRequest


def retrieval_agent(state, ctx):
    request = ResearchRequest.model_validate({**state["user_filters"], "question": state["question"]})
    executed = set(state.get("executed_query_ids", []))
    pending = [task for task in state.get("retrieval_queries", []) if task.query_id not in executed]
    remaining = max(0, ctx.settings.max_retrieval_queries - ctx.retrievals)
    omitted = len(pending) > remaining
    pending = pending[:remaining]
    existing = {item.chunk_id for item in state.get("retrieved_evidence", [])}
    capacity = max(0, ctx.settings.max_evidence_passages - len(existing))
    if not pending or not capacity:
        return {"retrieval_exhausted": True, "limitations": ["No additional distinct evidence can be retrieved within the research budget."]}

    def run(task):
        try:
            result = ctx.retrieve(SearchRequest(query=task.query, ticker=task.ticker, fiscal_year=task.fiscal_year,
                form_type=task.form_type, section=task.section, accession_number=task.accession_number,
                period_end=task.period_end, retrieval_mode=request.retrieval_mode,
                top_k=min(request.top_k or ctx.settings.retrieval_top_k, ctx.settings.retrieval_candidate_k, capacity)))
            evidence = [item for item in result.evidence if item.ticker == task.ticker and item.fiscal_year == task.fiscal_year
                        and item.form_type == task.form_type and (not task.section or item.section.casefold() == task.section.casefold())
                        and (not task.accession_number or item.accession_number == task.accession_number)
                        and (not task.period_end or item.period_end == task.period_end)
                        and (not request.as_of or item.filing_date <= request.as_of)]
            return evidence, None, None if evidence else f"{task.ticker} FY {task.fiscal_year}: no matching passages were retrieved."
        except AppError as exc:
            return [], exc.code, f"{task.ticker}: document retrieval was unavailable ({exc.code})."
        except Exception:
            return [], "RETRIEVAL_FAILED", f"{task.ticker}: document retrieval was unavailable."

    if len({task.ticker for task in pending}) > 1:
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(run, pending))
    else:
        results = [run(task) for task in pending]
    new, errors, limitations = [], [], []
    for evidence, error, limitation in results:
        if error:
            errors.append(error)
        if limitation:
            limitations.append(limitation)
        for item in evidence:
            if item.chunk_id not in existing and len(new) < capacity:
                existing.add(item.chunk_id)
                new.append(item)
    if omitted:
        limitations.append("Some document queries could not run within the research budget.")
    return {"retrieved_evidence": new, "executed_query_ids": [task.query_id for task in pending],
            "retrieval_exhausted": omitted,
            "errors": errors, "limitations": limitations}
