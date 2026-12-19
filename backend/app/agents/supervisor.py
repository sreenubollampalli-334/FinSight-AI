import re
from datetime import date

from app.financial.metrics import CalculatedMetric, FinancialMetric
from app.financial.question_routing import ALIASES
from app.models.enums import FormType
from app.rag.query_processor import COMPANY_PATTERNS
from app.schemas.research import ResearchPlan, ResearchRequest
from app.services.companies import supported_company


def effective_request(request: ResearchRequest):
    match = re.search(r"\bas of\s+(\d{4}-\d{2}-\d{2})\b", request.question, re.IGNORECASE)
    if request.as_of is not None:
        return request, None
    if match:
        try:
            cutoff = date.fromisoformat(match.group(1))
            if cutoff > date.today():
                raise ValueError
            return request.model_copy(update={"as_of": cutoff}), None
        except ValueError:
            return request, "Specify a valid historical as-of date."
    if re.search(r"\bas of\b", request.question, re.IGNORECASE):
        return request, "Specify the as_of date in YYYY-MM-DD format."
    return request, None


def make_plan(request: ResearchRequest) -> ResearchPlan:
    request, cutoff_problem = effective_request(request)
    question = request.question.casefold()
    normalized = " ".join(re.sub(r"[-_'’]", " ", question).split())
    companies = list(dict.fromkeys(supported_company(ticker).ticker for ticker in request.tickers))
    if not companies:
        companies = [ticker for ticker, pattern in COMPANY_PATTERNS.items() if re.search(pattern, question, re.IGNORECASE)]
    question_without_cutoff = re.sub(r"\bas of\s+\d{4}-\d{2}-\d{2}\b", "", question)
    mentioned_years = sorted({int(year) for year in (
        re.findall(r"\b(?:19|20)\d{2}\b", question_without_cutoff)
        + re.findall(r"\b(?:fy\s*|fiscal(?:\s+year)?\s+)((?:19|20)\d{2})\b", question_without_cutoff)
    )})
    annual = bool(re.search(r"\b10-k\b|\bannual (?:report|filing)\b", question))
    quarterly = bool(re.search(r"\b10-q\b|\bquarterly (?:report|filing)\b", question))
    form = request.form_type or (FormType.TEN_Q if quarterly and not annual else FormType.TEN_K)
    years = []
    if request.fiscal_year is not None:
        years = [request.fiscal_year]
    elif request.start_year is not None:
        years = list(range(request.start_year, request.end_year + 1))
    else:
        years = mentioned_years
    aliases = {metric.value.replace("_", " "): metric for enum in (FinancialMetric, CalculatedMetric) for metric in enum}
    aliases.update(ALIASES)
    metric_pattern = re.compile(r"\b(" + "|".join(re.escape(phrase) for phrase in sorted(aliases, key=len, reverse=True)) + r")\b")
    metrics = list(dict.fromkeys(request.metrics or [aliases[match.group()] for match in metric_pattern.finditer(normalized)]))
    qualitative = bool(re.search(r"\b(risks?|strategy|supply chain|business operations|outlook|competition|competitive|qualitative|disclosures?|why|explain)\b", normalized))
    performance = bool(re.search(r"\b(financial performance|financial health|financial overview)\b", normalized))
    trend = request.start_year is not None or bool(re.search(r"\b(trends?|historical|over time|from \d{4} to \d{4})\b", question))
    comparison = bool(re.search(r"\b(compare|comparison|versus|vs)\b", normalized))
    if performance and not metrics:
        metrics = [FinancialMetric.REVENUE, CalculatedMetric.REVENUE_GROWTH,
                   CalculatedMetric.NET_PROFIT_MARGIN, CalculatedMetric.FREE_CASH_FLOW]
    if not metrics and comparison and not qualitative:
        metrics = [FinancialMetric.REVENUE, CalculatedMetric.REVENUE_GROWTH, CalculatedMetric.NET_PROFIT_MARGIN]
    if len(companies) > 2:
        return ResearchPlan(intent="clarification_required", companies=[], fiscal_years=[], metrics=[],
                            objective="Select companies", message="Choose at most two supported companies.")
    future = any(year > date.today().year for year in mentioned_years + years) and bool(re.search(
        r"\b(will|forecast|predict|future|projection)\b", question))
    if future or re.search(r"\b(stock price prediction|buy or sell|investment advice|write a (?:poem|haiku|song|story|joke))\b", normalized):
        return ResearchPlan(intent="unsupported_question", companies=companies, fiscal_years=years[:20], metrics=[],
                            objective="Determine evidence availability",
                            message="Historical filings cannot verify the requested future or unsupported outcome.")
    problem = None
    if cutoff_problem:
        problem = cutoff_problem
    elif not request.form_type and annual and quarterly:
        problem = "Specify a single annual or quarterly filing form."
    elif not companies:
        problem = "Specify one or two supported company names or tickers."
    elif len(metrics) > 8:
        problem = "Select at most eight registered financial metrics."
    elif comparison and len(companies) != 2:
        problem = "Select two distinct supported companies for comparison."
    elif metrics and form == FormType.TEN_Q:
        problem = "Financial calculations in the research workflow use annual 10-K periods."
    elif metrics and not qualitative and request.section and request.section.casefold() != "financial statements":
        problem = "The document section filter does not select structured financial facts."
    elif metrics and not years:
        problem = "Specify a fiscal year for financial research."
    elif (request.fiscal_year is None and request.start_year is None and years and not trend
          and not re.search(r"\b(?:fy\s*|fiscal(?:\s+year)?\s+)\d{4}\b|\b\d{4}\s+(?:annual|10-k)\b", question)):
        problem = "Specify whether the requested year is a fiscal reporting year."
    elif trend and (len(years) < 2 or max(years) - min(years) >= 20 or len(companies) != 1
                    or len(metrics) != 1 or not isinstance(metrics[0], FinancialMetric)):
        problem = "Select one company, one reported financial metric and an annual range of at most 20 years."
    elif not trend and len(years) > 1:
        problem = "Specify one fiscal year, or request a historical trend."
    elif not metrics and not qualitative:
        qualitative = True  # Other company-specific filing research uses evidence rather than guessing.
    if problem:
        return ResearchPlan(intent="clarification_required", companies=companies, fiscal_years=years[:20],
                            metrics=metrics[:8], objective="Resolve request", message=problem)
    if trend:
        years = list(range(min(years), max(years) + 1))
        intent = "historical_trend"
    elif metrics and qualitative:
        intent = "mixed_research"
    elif len(companies) == 2 and metrics:
        intent = "company_comparison"
    elif metrics:
        intent = "financial_calculation" if any(isinstance(metric, CalculatedMetric) for metric in metrics) else "financial_metric"
    else:
        intent = "qualitative_research"
    return ResearchPlan(intent=intent, companies=companies, fiscal_years=years, metrics=metrics,
                        form_type=form, document_evidence=qualitative or intent == "qualitative_research",
                        financial_tools=bool(metrics), objective="Research the requested companies using SEC evidence and financial tools.")


def supervisor(state, ctx):
    request = ResearchRequest.model_validate({**state["user_filters"], "question": state["question"]})
    plan = make_plan(request)
    if state.get("memory_clarification"):
        plan = ResearchPlan(intent="clarification_required", companies=[], fiscal_years=[], metrics=[],
                            objective="Resolve conversation reference", message=state["memory_clarification"])
    request, _ = effective_request(request)
    return {"research_plan": plan, "research_intent": plan.intent, "companies": plan.companies,
            "fiscal_years": plan.fiscal_years, "required_metrics": plan.metrics,
            "user_filters": request.model_dump(mode="json", exclude={"question"}),
            "normalized_question": " ".join(request.question.split()),
            "limitations": [plan.message] if plan.message else []}
