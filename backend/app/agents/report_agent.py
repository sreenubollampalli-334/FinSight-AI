from datetime import datetime, timezone

from app.schemas.reports import ReportPeriod, ResearchReport
from app.services.verification_service import financial_proofs


def report_agent(state, ctx):
    plan = state.get("research_plan")
    verified = state.get("verified_claims", [])
    rejected = state.get("rejected_claims", [])
    errors = state.get("errors", [])
    intent = plan.intent if plan else "unsupported_question"
    if "RESEARCH_CANCELLED" in errors:
        status = "cancelled"
    elif intent == "clarification_required":
        status = "clarification_required"
    elif intent == "unsupported_question" and plan is not None:
        status = "insufficient_evidence"
    elif not verified:
        status = "failed" if errors else "insufficient_evidence"
    else:
        tools = state.get("tool_results", [])
        covered = {(claim.company_ticker, claim.fiscal_year) for claim in verified if not claim.tool_result_ids}
        document_gap = plan and plan.document_evidence and any(
            (ticker, year) not in covered for ticker in plan.companies for year in plan.fiscal_years
        )
        incomplete = (errors or rejected or document_gap or state.get("retrieval_exhausted") or state.get("retrieval_plan_truncated") or
                      len(tools) != len(state.get("tool_tasks", []))
                      or any(tool.status != "completed" for tool in tools))
        status = "partial" if incomplete else "completed"
    valid_ids = {claim.claim_id for claim in verified}
    citation_ids = {identifier for claim in verified for identifier in claim.citation_ids}
    proofs = [proof for tool in state.get("tool_results", []) for proof in financial_proofs(tool)
              if proof.claim.claim_id in valid_ids]
    facts, calculations, periods = {}, {}, {}
    for proof in proofs:
        for item in proof.facts:
            facts[(item.ticker, item.metric, item.fiscal_year, item.period_end, item.accession_number)] = item
        for item in proof.calculations:
            calculations[(item.ticker, item.metric, item.reporting_period.fiscal_year)] = item
        for value, period in zip(proof.claim.numeric_values, proof.periods):
            periods[(value.ticker, value.fiscal_year, value.period_end)] = ReportPeriod(
                ticker=value.ticker, fiscal_year=value.fiscal_year, period_end=value.period_end, period_start=period.period_start)
    for claim in verified:
        if claim.period_end is not None:
            periods.setdefault((claim.company_ticker, claim.fiscal_year, claim.period_end), ReportPeriod(
                ticker=claim.company_ticker, fiscal_year=claim.fiscal_year, period_end=claim.period_end))
    findings = [claim.text for claim in verified]
    limitations = list(dict.fromkeys(state.get("limitations", [])))
    if any(not claim.tool_result_ids for claim in verified):
        limitations.append("Qualitative verification is an evidence-support assessment by a language model; it does not guarantee factual correctness.")
    if not findings and not limitations:
        limitations.append("No claims with sufficient verified evidence could be retained.")
    summary = "\n\n".join(findings) if findings else (plan.message if plan and plan.message else "No verified findings are available.")
    report = ResearchReport(
        research_id=state["research_id"], question=state["question"], research_intent=intent,
        executive_summary=summary, companies=plan.companies if plan else [],
        reporting_periods=list(periods.values()), key_findings=findings,
        financial_metrics=list(facts.values()), financial_calculations=list(calculations.values()),
        historical_trends=[proof.trend for proof in proofs if proof.trend],
        company_comparison=[proof.comparison for proof in proofs if proof.comparison],
        verified_claims=verified,
        citations=[citation for citation in state.get("citations", []) if citation.citation_id in citation_ids],
        verification_summary=state.get("verification_results", []), limitations=list(dict.fromkeys(limitations)),
        warnings=state.get("warnings", []), status=status, model_id=ctx.model_id,
        generated_at=datetime.now(timezone.utc), execution_statistics=ctx.statistics(state),
    )
    return {"final_report": report, "status": status}
