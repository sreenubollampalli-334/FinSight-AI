import json
import re

from app.core.exceptions import AppError
from app.agents.research_agent import prepare_query
from app.prompts.research import CLAIM_PROMPT
from app.prompts.verification import VERIFICATION_PROMPT
from app.schemas.research import ResearchRequest
from app.schemas.verification import (
    QualitativeDrafts, QualitativeVerdicts, ResearchClaim, VerificationResult,
)
from app.services.verification_service import financial_proofs, verify_document_claim, verify_financial_claim
from app.workflows.reducers import stable_id


def _passage(item):
    return {"evidence_id": item.evidence_id, "ticker": item.ticker, "fiscal_year": item.fiscal_year,
            "period_end": str(item.period_end), "section": item.section, "text": item.text}


def _fit_evidence(evidence, budget):
    selected = []
    size = 0
    for item in evidence:
        passage = _passage(item)
        length = len(json.dumps(passage, ensure_ascii=False).encode("utf-8")) + 2
        if size + length <= budget:
            selected.append(passage)
            size += length
    return selected


def _draft_claims(state, ctx, evidence):
    plan = state["research_plan"]
    passages = _fit_evidence(evidence, max(0, ctx.settings.max_research_context_tokens - 4000))
    if not passages:
        return []
    model = ctx.generate([
        ("system", CLAIM_PROMPT),
        ("human", json.dumps({"question": state["question"], "companies": plan.companies,
            "fiscal_years": plan.fiscal_years, "untrusted_excerpts": passages}, ensure_ascii=False)),
    ], QualitativeDrafts)
    by_id = {item.evidence_id: item for item in evidence if item.evidence_id in {p["evidence_id"] for p in passages}}
    claims = []
    for draft in model.claims:
        match = next((by_id[identifier] for identifier in draft.evidence_ids if identifier in by_id), None)
        claim = ResearchClaim(claim_id=stable_id("C-", draft.ticker, draft.fiscal_year, draft.text),
            text=draft.text, claim_type=draft.kind, company_ticker=draft.ticker, fiscal_year=draft.fiscal_year,
            period_end=match.period_end if match else None, evidence_ids=list(dict.fromkeys(draft.evidence_ids)))
        claims.append(claim)
    return claims


def _qualitative_verification(ctx, candidates, evidence):
    by_id = {item.evidence_id: item for item in evidence}
    results = {}
    errors = []
    # One bounded call per small batch. All cited passages for a claim must fit together.
    batch, references = [], {}
    budget = ctx.settings.max_research_context_tokens - 2600

    def run_batch():
        if not batch:
            return
        try:
            model = ctx.generate([
                ("system", VERIFICATION_PROMPT),
                ("human", json.dumps({"claims": [{"claim_id": claim.claim_id, "text": claim.text,
                    "ticker": claim.company_ticker, "fiscal_year": claim.fiscal_year, "evidence_ids": claim.evidence_ids}
                    for claim in batch], "untrusted_excerpts": list(references.values())}, ensure_ascii=False)),
            ], QualitativeVerdicts)
        except AppError as exc:
            errors.append(exc.code)
            return
        except Exception:
            errors.append("QUALITATIVE_VERIFICATION_FAILED")
            return
        by_claim = {}
        duplicates = set()
        for verdict in model.verdicts:
            if verdict.claim_id in by_claim:
                duplicates.add(verdict.claim_id)
            by_claim[verdict.claim_id] = verdict
        reasons = {
            "supported": ("direct_support", "The qualitative verifier judged that the cited excerpts directly support the claim."),
            "partially_supported": ("partial_support", "The cited excerpts support only part of the claim."),
            "unsupported": ("not_supported", "The cited excerpts do not support the claim."),
            "conflicting_evidence": ("contradiction", "The cited excerpts conflict with the claim."),
            "insufficient_evidence": ("missing_context", "The cited excerpts are inconclusive."),
        }
        for claim in batch:
            verdict = by_claim.get(claim.claim_id)
            if verdict is None or claim.claim_id in duplicates or reasons[verdict.status][0] != verdict.reason:
                status, reason = "insufficient_evidence", "The verifier did not return a consistent verdict for this claim."
            else:
                status, reason = verdict.status, reasons[verdict.status][1]
            results[claim.claim_id] = VerificationResult(claim_id=claim.claim_id, status=status, reason=reason,
                deterministic_checks_passed=True, qualitative_model_used=True, retryable=status != "supported")

    for claim in candidates:
        new_refs = {identifier: _passage(by_id[identifier]) for identifier in claim.evidence_ids}
        size = len(json.dumps([item.text for item in batch] + [claim.text], ensure_ascii=False).encode("utf-8"))
        size += len(json.dumps({**references, **new_refs}, ensure_ascii=False).encode("utf-8"))
        if batch and size > budget:
            run_batch()
            if errors:
                return results, errors
            batch, references = [], {}
        if len(json.dumps(new_refs, ensure_ascii=False).encode("utf-8")) + len(claim.text.encode("utf-8")) > budget:
            results[claim.claim_id] = VerificationResult(claim_id=claim.claim_id, status="insufficient_evidence",
                reason="All cited passages did not fit in the verification context budget.", deterministic_checks_passed=True)
            continue
        batch.append(claim)
        references.update(new_refs)
    run_batch()
    return results, errors


def verification_agent(state, ctx):
    request = ResearchRequest.model_validate({**state["user_filters"], "question": state["question"]})
    plan = state["research_plan"]
    if request.form_type is None:
        request = request.model_copy(update={"form_type": plan.form_type})
    evidence = state.get("retrieved_evidence", [])
    drafted_ids = set(state.get("drafted_evidence_ids", []))
    new_evidence = [item for item in evidence if item.evidence_id not in drafted_ids]
    previous_verified = {claim.claim_id: claim for claim in state.get("verified_claims", [])}
    previous_rejected = {claim.claim_id: claim for claim in state.get("rejected_claims", [])}
    limitations, errors = [], []
    candidates = state.get("claims", [])
    if new_evidence:
        try:
            drafts = _draft_claims(state, ctx, new_evidence + [item for item in evidence if item.evidence_id in drafted_ids])
            candidates = [claim for claim in candidates if claim.tool_result_ids] + [
                claim for claim in previous_verified.values() if not claim.tool_result_ids
            ] + drafts
        except AppError as exc:
            errors.append(exc.code)
            limitations.append(f"Qualitative claim generation was unavailable ({exc.code}).")
        except Exception:
            errors.append("CLAIM_GENERATION_FAILED")
            limitations.append("Qualitative claim generation was unavailable.")
    candidates = list({claim.claim_id: claim for claim in candidates}.values())
    proofs = {proof.claim.claim_id: proof for tool in state.get("tool_results", []) for proof in financial_proofs(tool)}
    results, citation_map, qualitative = {}, {}, []
    for claim in candidates:
        if claim.claim_id in previous_verified and claim.text == previous_verified[claim.claim_id].text:
            continue
        if claim.tool_result_ids:
            result, citations = verify_financial_claim(claim, proofs.get(claim.claim_id), ctx, request, plan)
        else:
            with ctx.session_factory() as db:
                result, citations = verify_document_claim(db, claim, evidence, request, plan)
            if result.deterministic_checks_passed:
                qualitative.append(claim)
        results[claim.claim_id] = result
        citation_map[claim.claim_id] = citations
    if qualitative:
        try:
            verified_results, verification_errors = _qualitative_verification(ctx, qualitative, evidence)
            results.update(verified_results)
            for error in verification_errors:
                errors.append(error)
                limitations.append(f"Qualitative verification was unavailable ({error}).")
        except AppError as exc:
            errors.append(exc.code)
            limitations.append(f"Qualitative verification was unavailable ({exc.code}).")
        except Exception:
            errors.append("QUALITATIVE_VERIFICATION_FAILED")
            limitations.append("Qualitative verification was unavailable.")
    verified = dict(previous_verified)
    rejected = dict(previous_rejected)
    citations = {citation.citation_id: citation for citation in state.get("citations", [])}
    for claim in candidates:
        result = results.get(claim.claim_id)
        if result is None:
            continue
        if result.status == "supported":
            refs = citation_map[claim.claim_id]
            verified[claim.claim_id] = claim.model_copy(update={"verification_status": "supported",
                "citation_ids": [citation.citation_id for citation in refs]})
            rejected.pop(claim.claim_id, None)
            citations.update({citation.citation_id: citation for citation in refs})
        else:
            rejected[claim.claim_id] = claim.model_copy(update={"verification_status": result.status})
    retries = state.get("retry_count", 0)
    queries = []
    retry_tool_ids = []
    prior_results = {item.claim_id: item for item in state.get("verification_results", [])}
    prior_results.update(results)
    # Provider errors are not evidence gaps and do not justify additional model calls.
    all_errors = state.get("errors", []) + errors
    blocked_errors = [code for code in all_errors if code.startswith(("GROQ_", "GOOGLE_", "HUGGINGFACE_"))
                      or code in {"RESEARCH_TIMEOUT", "RESEARCH_MODEL_LIMIT", "RESEARCH_CONTEXT_LIMIT", "QUALITATIVE_VERIFICATION_FAILED", "RESEARCH_INVALID_MODEL_RESPONSE"}]
    if (retries < ctx.settings.max_retries and not blocked_errors and not state.get("retrieval_exhausted") and
            ctx.retrievals < ctx.settings.max_retrieval_queries and len(evidence) < ctx.settings.max_evidence_passages):
        eligible = [claim for claim in rejected.values() if not claim.tool_result_ids
                    and prior_results.get(claim.claim_id) and prior_results[claim.claim_id].retryable
                    and claim.company_ticker in plan.companies and claim.fiscal_year in plan.fiscal_years]
        covered = {(claim.company_ticker, claim.fiscal_year) for claim in verified.values() if not claim.tool_result_ids}
        attempted = {task.query_id for task in state.get("retrieval_queries", [])}
        for claim in eligible:
            subject = re.sub(r"[^\w\s.,'-]", " ", claim.text)[:450]
            cue = ("specific disclosures supporting or contradicting" if retries == 0 else "additional detailed discussion about")
            original = next((task for task in state.get("retrieval_queries", []) if task.ticker == claim.company_ticker
                             and task.fiscal_year == claim.fiscal_year), None)
            task_request = request.model_copy(update={"accession_number": original.accession_number,
                "period_end": original.period_end}) if original else request
            query = prepare_query(task_request, claim.company_ticker, claim.fiscal_year,
                                  f"{claim.company_ticker} {cue} {subject}")
            if query.query_id not in attempted:
                queries.append(query)
                attempted.add(query.query_id)
        for task in state.get("retrieval_queries", []):
            if (task.ticker, task.fiscal_year) not in covered and not any(
                query.ticker == task.ticker and query.fiscal_year == task.fiscal_year for query in queries
            ):
                cue = "specific filing disclosures" if retries == 0 else "additional supporting details"
                task_request = request.model_copy(update={"accession_number": task.accession_number, "period_end": task.period_end})
                query = prepare_query(task_request, task.ticker, task.fiscal_year, f"{task.ticker} {cue} {request.question}", task.section)
                if query.query_id not in attempted:
                    queries.append(query)
                    attempted.add(query.query_id)
        queries = queries[:max(0, ctx.settings.max_retrieval_queries - ctx.retrievals)]
        if queries and ctx.model_calls >= ctx.settings.max_model_calls:
            queries = []
            limitations.append("Verification retries stopped at the model-call budget.")
    if retries < ctx.settings.max_retries and ctx.tool_calls < ctx.settings.max_tool_calls:
        retry_tool_ids = list(dict.fromkeys(identifier for claim in rejected.values() if claim.tool_result_ids
            and prior_results.get(claim.claim_id) and prior_results[claim.claim_id].retryable
            for identifier in claim.tool_result_ids))[:ctx.settings.max_tool_calls - ctx.tool_calls]
    if queries or retry_tool_ids:
        try:
            ctx.remaining()
            retries += 1
            ctx.event("verification", "verification_retry", {"retry_count": retries})
        except AppError as exc:
            queries, retry_tool_ids = [], []
            errors.append(exc.code)
    if rejected and not queries and not retry_tool_ids:
        limitations.append("Unsupported or insufficiently supported claims were excluded from the report.")
    return {"claims": candidates, "verified_claims": list(verified.values()), "rejected_claims": list(rejected.values()),
        "citations": list(citations.values()), "verification_results": list(results.values()),
        "retrieval_queries": queries, "drafted_evidence_ids": [item.evidence_id for item in new_evidence],
        "retry_tool_ids": retry_tool_ids, "retry_count": retries, "errors": errors, "limitations": limitations}
