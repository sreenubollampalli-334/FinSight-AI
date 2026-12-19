from dataclasses import dataclass, field
from datetime import date
from decimal import localcontext
import re

from app.core.exceptions import AppError
from app.financial.calculations import calculate, trend_growth
from app.financial.metrics import METRICS
from app.financial.validation import matches_period
from app.rag.citations import validate_citations
from app.rag.query_processor import COMPANY_PATTERNS
from app.schemas.financial import (
    CalculationResult, ComparisonEntry, ComparisonResponse, FactResult, FinancialFact,
    FinancialMetricsResponse, ReportingPeriod, TrendPoint, TrendResponse,
)
from app.schemas.rag import DraftClaim, Evidence
from app.schemas.research import ToolResult
from app.schemas.verification import NumericValue, ResearchCitation, ResearchClaim, VerificationResult
from app.services.companies import supported_company
from app.services.sec import SEC_FACTS, validate_sec_url
from app.workflows.reducers import stable_id


RESULT_SCHEMAS = {
    "metric": FinancialMetricsResponse,
    "calculation": CalculationResult,
    "comparison": ComparisonResponse,
    "trend": TrendResponse,
}


@dataclass
class FinancialProof:
    claim: ResearchClaim
    facts: list[FinancialFact]
    calculations: list[CalculationResult] = field(default_factory=list)
    comparison: ComparisonEntry | None = None
    trend: TrendPoint | None = None
    periods: list[ReportingPeriod] = field(default_factory=list)


def _display(value, unit):
    if unit in {"%", "ratio", "percentage_points"}:
        return f"{value:.4f} {unit.replace('_', ' ')}"
    return f"{value:,f} {unit}"


def _value(ticker, period, value, unit, currency):
    return NumericValue(ticker=ticker, fiscal_year=period.fiscal_year, period_end=period.period_end,
                        value=value, unit=unit, currency=currency)


def _result_parts(result, period):
    if isinstance(result, FactResult):
        if (result.status != "completed" or result.fact is None or period is None
                or result.fact.metric != result.metric):
            return None
        fact = result.fact
        return _value(fact.ticker, period, fact.value, fact.unit, fact.currency), [fact], []
    if result.status != "completed" or result.value is None or result.reporting_period is None:
        return None
    facts = list(result.input_facts.values())
    currency = facts[0].currency if facts else None
    return _value(result.ticker, result.reporting_period, result.value, result.unit, currency), facts, [result]


def _single_proof(tool, metric, result, period, trend=None):
    parts = _result_parts(result, period)
    if parts is None:
        return None
    value, facts, calculations = parts
    text = f"{value.ticker} FY {value.fiscal_year} {metric.replace('_', ' ')} was {_display(value.value, value.unit)} (period ended {value.period_end})."
    if trend and trend.year_over_year_growth and trend.year_over_year_growth.status == "completed":
        growth = trend.year_over_year_growth
        text += f" Year-over-year change was {_display(growth.value, '%')}."
        facts += list(growth.input_facts.values())
    claim = ResearchClaim(claim_id=stable_id("C-", tool.result_id, metric, value.ticker, value.fiscal_year),
        text=text, claim_type="calculated_metric" if calculations else "reported_fact",
        company_ticker=value.ticker, fiscal_year=value.fiscal_year, period_end=value.period_end,
        tool_result_ids=[tool.result_id], metric=metric, numeric_values=[value])
    return FinancialProof(claim, facts, calculations, trend=trend, periods=[period or result.reporting_period])


def financial_proofs(tool: ToolResult) -> list[FinancialProof]:
    if not tool.data or tool.status == "failed":
        return []
    payload = RESULT_SCHEMAS[tool.kind].model_validate(tool.data)
    proofs = []
    if tool.kind == "metric":
        if (payload.ticker != tool.arguments["ticker"] or payload.fiscal_year != tool.arguments["fiscal_year"]
                or payload.fiscal_period != tool.arguments.get("fiscal_period", "FY")):
            return []
        for result in payload.metrics:
            if result.metric.value != tool.arguments["metric"]:
                continue
            proof = _single_proof(tool, result.metric.value, result, payload.reporting_period)
            if proof:
                proofs.append(proof)
    elif tool.kind == "calculation":
        expected_metric = "debt_to_equity_ratio" if tool.tool == "calculate_debt_to_equity" else tool.tool.removeprefix("calculate_")
        if (payload.ticker != tool.arguments["ticker"] or payload.metric.value != expected_metric
                or payload.reporting_period is None or payload.reporting_period.fiscal_year != tool.arguments["fiscal_year"]):
            return []
        proof = _single_proof(tool, payload.metric.value, payload, payload.reporting_period)
        if proof:
            proofs.append(proof)
    elif tool.kind == "trend":
        if (payload.ticker != tool.arguments["ticker"] or payload.metric.value != tool.arguments["metric"]
                or payload.start_year != tool.arguments["start_year"] or payload.end_year != tool.arguments["end_year"]):
            return []
        for point in payload.points:
            if (not payload.start_year <= point.fiscal_year <= payload.end_year or point.fact is None
                    or point.fact.fiscal_year != point.fiscal_year or point.fact.value != point.value or point.fact.unit != point.unit):
                continue
            proof = _single_proof(tool, payload.metric.value, FactResult(
                metric=payload.metric, status=point.status, fact=point.fact), point.reporting_period, trend=point)
            if proof:
                proofs.append(proof)
    else:
        if payload.tickers != tool.arguments["tickers"] or payload.fiscal_year != tool.arguments["fiscal_year"]:
            return []
        for entry in payload.comparisons:
            if (entry.metric.value not in tool.arguments.get("metrics", []) or entry.first.ticker != payload.tickers[0]
                    or entry.second.ticker != payload.tickers[1] or entry.first.evidence.metric != entry.metric
                    or entry.second.evidence.metric != entry.metric):
                continue
            left = _result_parts(entry.first.evidence, entry.first.reporting_period)
            right = _result_parts(entry.second.evidence, entry.second.reporting_period)
            if entry.status == "completed" and left and right and entry.difference is not None:
                first, first_facts, first_calcs = left
                second, second_facts, second_calcs = right
                text = (f"FY {first.fiscal_year} {entry.metric.value.replace('_', ' ')} was "
                        f"{_display(first.value, first.unit)} for {first.ticker} (ended {first.period_end}) and "
                        f"{_display(second.value, second.unit)} for {second.ticker} (ended {second.period_end}); "
                        f"first minus second was {_display(entry.difference, entry.unit)}.")
                if not entry.period_aligned:
                    text += " The companies have different fiscal reporting dates."
                claim = ResearchClaim(claim_id=stable_id("C-", tool.result_id, entry.metric.value),
                    text=text, claim_type="comparison", company_ticker=first.ticker, fiscal_year=first.fiscal_year,
                    period_end=first.period_end, metric=entry.metric.value, tool_result_ids=[tool.result_id],
                    numeric_values=[first, second], difference=entry.difference, difference_unit=entry.unit)
                proofs.append(FinancialProof(claim, first_facts + second_facts, first_calcs + second_calcs,
                    comparison=entry, periods=[entry.first.reporting_period, entry.second.reporting_period]))
            else:
                for side in (entry.first, entry.second):
                    proof = _single_proof(tool, entry.metric.value, side.evidence, side.reporting_period)
                    if proof:
                        proofs.append(proof)
    return proofs


def _fact_citation(fact: FinancialFact) -> ResearchCitation:
    return ResearchCitation(citation_id=stable_id("F-", fact.accession_number, fact.xbrl_tag, fact.period_end, fact.period_start),
        ticker=fact.ticker, fiscal_year=fact.fiscal_year, period_end=fact.period_end,
        accession_number=fact.accession_number, filing_date=fact.filing_date, source_url=fact.source_url,
        xbrl_tag=fact.xbrl_tag, xbrl_source_url=fact.xbrl_source_url)


def _recalculate(result: CalculationResult) -> bool:
    if result.reporting_period is None:
        return False
    available = {}
    for fact in result.input_facts.values():
        key = (fact.metric, fact.fiscal_year - result.reporting_period.fiscal_year)
        if key in available and available[key] != fact:
            return False
        available[key] = fact
    recomputed = calculate(result.metric, result.ticker, result.reporting_period, available)
    return (recomputed.status == "completed" and recomputed.value == result.value and recomputed.unit == result.unit
            and recomputed.formula == result.formula and recomputed.input_facts == result.input_facts
            and recomputed.source_citations == result.source_citations)


def _reject(claim, reason, *, status="unsupported", retryable=False):
    return VerificationResult(claim_id=claim.claim_id, status=status, reason=reason,
                              deterministic_checks_passed=False, retryable=retryable)


def verify_financial_claim(claim: ResearchClaim, proof: FinancialProof | None, ctx, request, plan):
    if proof is None or claim.model_dump(exclude={"citation_ids", "verification_status"}) != proof.claim.model_dump(
        exclude={"citation_ids", "verification_status"}
    ):
        return _reject(claim, "Claim wording, values or references differ from its deterministic tool result.",
                       status="conflicting_evidence"), []
    if any(value.ticker not in plan.companies or value.fiscal_year not in plan.fiscal_years for value in claim.numeric_values):
        return _reject(claim, "Claim company or fiscal year is outside the research plan."), []
    if not proof.facts or any(not fact.value.is_finite() for fact in proof.facts):
        return _reject(claim, "Missing or invalid financial inputs.", status="insufficient_evidence"), []
    as_of = request.as_of or date.today()
    try:
        for fact in proof.facts:
            ctx.remaining()
            validate_sec_url(fact.source_url)
            if (fact.company_cik != supported_company(fact.ticker).cik or fact.ticker not in plan.companies
                    or fact.filing_date > as_of or fact.xbrl_source_url != f"{SEC_FACTS}CIK{fact.company_cik}.json"
                    or (request.accession_number and fact.accession_number != request.accession_number)):
                return _reject(claim, "Financial source identity, filing date or explicit filters do not match."), []
            original = ctx.resolve_fact(fact, as_of)
            if original.status != "completed" or original.fact != fact:
                return _reject(claim, "Financial fact differs from the verified XBRL snapshot.",
                    status="conflicting_evidence", retryable=original.status == "completed" and original.fact is not None), []
    except AppError as exc:
        return _reject(claim, f"Financial source verification unavailable ({exc.code}).", status="insufficient_evidence"), []
    for value, period in zip(claim.numeric_values, proof.periods):
        if period is None or period.fiscal_year != value.fiscal_year or period.period_end != value.period_end:
            return _reject(claim, "Claim reporting period does not match its financial result."), []
        if request.period_end and value.period_end != request.period_end:
            return _reject(claim, "Claim reporting period does not match the requested date."), []
        if not any(fact.ticker == value.ticker and fact.fiscal_year == value.fiscal_year
                   and matches_period(fact, period, METRICS[fact.metric].duration) for fact in proof.facts):
            return _reject(claim, "Financial inputs do not establish the stated reporting period."), []
    if any(not _recalculate(result) for result in proof.calculations):
        return _reject(claim, "Recalculation failed or formula inputs did not agree.", status="conflicting_evidence"), []
    if proof.comparison:
        entry = proof.comparison
        first, second = claim.numeric_values
        with localcontext() as context:
            context.prec = 50
            difference = first.value - second.value
        if (first.unit != second.unit or difference != entry.difference or entry.difference != claim.difference
                or entry.first.value != first.value or entry.second.value != second.value
                or entry.first.unit != first.unit or entry.second.unit != second.unit
                or entry.unit != ("percentage_points" if first.unit == "%" else first.unit)
                or entry.period_aligned != (entry.first.reporting_period == entry.second.reporting_period)):
            return _reject(claim, "Comparison values, units, difference or period disclosure do not agree.",
                           status="conflicting_evidence"), []
    if proof.trend and proof.trend.year_over_year_growth and proof.trend.year_over_year_growth.status == "completed":
        growth = proof.trend.year_over_year_growth
        recomputed = trend_growth(proof.trend.fact, growth.input_facts.get("previous"), proof.trend.reporting_period)
        if recomputed != growth:
            return _reject(claim, "Historical growth does not match the original adjacent-period calculation."), []
    citations = list({citation.citation_id: citation for citation in map(_fact_citation, proof.facts)}.values())
    return VerificationResult(claim_id=claim.claim_id, status="supported",
        reason="Exact Decimal values, reporting dates, source facts and deterministic calculations verified.",
        deterministic_checks_passed=True), citations


def verify_document_claim(db, claim: ResearchClaim, evidence: list[Evidence], request, plan):
    by_id = {item.evidence_id: item for item in evidence}
    if (not claim.evidence_ids or any(item not in by_id for item in claim.evidence_ids)
            or claim.company_ticker not in plan.companies or claim.fiscal_year not in plan.fiscal_years):
        return _reject(claim, "Document evidence or company/period identity is missing.", retryable=True,
                       status="insufficient_evidence"), []
    references = [by_id[item] for item in claim.evidence_ids]
    if any(item.ticker != claim.company_ticker or item.fiscal_year != claim.fiscal_year or item.period_end is None
           or item.period_end != claim.period_end or (request.as_of and item.filing_date > request.as_of)
           or item.form_type != (request.form_type or "10-K")
           or (request.accession_number and item.accession_number != request.accession_number)
           or (request.period_end and item.period_end != request.period_end)
           or (request.section and item.section.casefold() != request.section.casefold()) for item in references):
        return _reject(claim, "Referenced filing identity or reporting period conflicts with the request."), []
    # Financial figures must come through the numerical path. Form and fiscal-year labels are permitted.
    text = re.sub(r"\b10-[KQ]\b", "", claim.text, flags=re.IGNORECASE).replace(str(claim.fiscal_year), "")
    if claim.numeric_values or claim.tool_result_ids or re.search(r"\d|\b(?:percent|billion|million|thousand)\b", text, re.IGNORECASE):
        return _reject(claim, "Qualitative claims cannot introduce unverified numerical figures."), []
    if any(ticker != claim.company_ticker and re.search(pattern, claim.text, re.IGNORECASE)
           for ticker, pattern in COMPANY_PATTERNS.items()):
        return _reject(claim, "The claim refers to a different supported company without its own evidence."), []
    if re.search(r"ignore .{0,40}(?:instructions|system|prompt)|system prompt|developer message|"
                 r"recommend (?:buying|selling)|you should (?:buy|sell)", claim.text, re.IGNORECASE):
        return _reject(claim, "The claim contains instructions or investment advice instead of a filing disclosure."), []
    draft = DraftClaim(text=claim.text, evidence_ids=claim.evidence_ids, kind="fact")
    verified, citations = validate_citations(db, [draft], references)
    if not verified or not citations:
        return _reject(claim, "Document citations did not resolve to trusted stored filing metadata."), []
    resolved = [ResearchCitation(citation_id=item.evidence_id, ticker=item.ticker, fiscal_year=item.fiscal_year,
        period_end=item.period_end, accession_number=item.accession_number, filing_date=by_id[item.evidence_id].filing_date,
        section=item.section, evidence_id=item.evidence_id, source_url=item.source_url,
        supporting_excerpt=item.supporting_excerpt) for item in citations]
    return VerificationResult(claim_id=claim.claim_id, status="insufficient_evidence",
        reason="Document citation metadata passed deterministic checks; qualitative support still requires verification.",
        deterministic_checks_passed=True, retryable=True), resolved
