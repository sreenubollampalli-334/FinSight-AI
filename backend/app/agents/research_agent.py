from datetime import date

from sqlalchemy import select

from app.core.exceptions import AppError
from app.financial.metrics import CalculatedMetric, FinancialMetric
from app.models import Filing
from app.models.enums import FilingStatus
from app.financial.xbrl_parser import parse_submissions
from app.schemas.research import RetrievalTask, ResearchRequest, ToolTask
from app.services.companies import supported_company
from app.workflows.reducers import stable_id


def _tool_task(name: str, arguments: dict) -> ToolTask:
    return ToolTask(tool=name, arguments=arguments, result_id=stable_id("T-", name, arguments))


def prepare_tools(plan, request: ResearchRequest) -> list[ToolTask]:
    if not plan.financial_tools:
        return []
    args = {"as_of": request.as_of.isoformat()} if request.as_of else {}
    if plan.intent == "historical_trend":
        return [_tool_task("get_financial_trend", {**args, "ticker": plan.companies[0],
            "metric": plan.metrics[0].value, "start_year": min(plan.fiscal_years), "end_year": max(plan.fiscal_years)})]
    year = plan.fiscal_years[0]
    if len(plan.companies) == 2:
        return [_tool_task("compare_companies", {**args, "tickers": plan.companies,
            "fiscal_year": year, "metrics": [metric.value for metric in plan.metrics]})]
    tasks = []
    for metric in plan.metrics:
        arguments = {**args, "ticker": plan.companies[0], "fiscal_year": year}
        if isinstance(metric, FinancialMetric):
            name = "get_financial_metric"
            arguments["metric"] = metric.value
        else:
            name = "calculate_debt_to_equity" if metric == CalculatedMetric.DEBT_TO_EQUITY else f"calculate_{metric.value}"
        tasks.append(_tool_task(name, arguments))
    return tasks


def prepare_query(request, ticker, year, query=None, section=None):
    query = query or request.question
    section = request.section or section
    return RetrievalTask(query_id=stable_id("Q-", ticker, year, query, section, request.accession_number),
        ticker=ticker, fiscal_year=year, query=query[:2000], form_type=request.form_type or "10-K",
        section=section, accession_number=request.accession_number, period_end=request.period_end)


def research_agent(state, ctx):
    plan = state["research_plan"]
    request = ResearchRequest.model_validate({**state["user_filters"], "question": state["question"]})
    if request.form_type is None:
        request = request.model_copy(update={"form_type": plan.form_type})
    limitations, errors, queries = [], [], []
    years = list(plan.fiscal_years)
    if plan.document_evidence:
        try:
            documents = ctx.documents()
        except AppError as exc:
            documents = []
            errors.append(exc.code)
            limitations.append("Indexed document retrieval is unavailable; structured financial tools remain available.")
        except Exception:
            documents = []
            errors.append("INDEX_UNAVAILABLE")
            limitations.append("Indexed document retrieval is unavailable; structured financial tools remain available.")
        eligible = [
            record for record in documents if record.get("ticker") in plan.companies
            and record.get("form_type") == (request.form_type or "10-K")
            and (not request.accession_number or record.get("accession_number") == request.accession_number)
            and (not request.period_end or record.get("period_end") == request.period_end.isoformat())
            and (not request.as_of or (record.get("filing_date") and date.fromisoformat(record["filing_date"]) <= request.as_of))
        ]
        if not years:
            available = {record.get("fiscal_year") for record in eligible} - {None}
            if len(available) != 1:
                plan = plan.model_copy(update={"intent": "clarification_required", "message": "Specify a fiscal year; no unique indexed reporting year could be resolved."})
                return {"research_plan": plan, "research_intent": plan.intent, "limitations": limitations + [plan.message],
                        "errors": errors}
            years = sorted(available)
            plan = plan.model_copy(update={"fiscal_years": years})
        for ticker in plan.companies:
            for year in years:
                matching = [item for item in eligible if item.get("ticker") == ticker and item.get("fiscal_year") == year]
                accessions = {item.get("accession_number") for item in matching}
                with ctx.session_factory() as db:
                    filings = db.scalars(select(Filing).where(
                        Filing.company_cik == supported_company(ticker).cik, Filing.fiscal_year == year,
                        Filing.status == FilingStatus.COMPLETED,
                    )).all()
                trusted = {filing.accession_number for filing in filings}
                if not accessions.intersection(trusted):
                    limitations.append(f"{ticker} FY {year}: no verified indexed filing is available for qualitative research.")
                    continue
                if len({item.get("period_end") for item in matching}) > 1 and not request.period_end and not request.accession_number:
                    limitations.append(f"{ticker} FY {year}: specify a reporting period or filing accession for document evidence.")
                    continue
                if "risk" in request.question.casefold():
                    query = f"{ticker} {request.question} Risk factors and supply chain disclosures"
                    section = "Risk factors"
                else:
                    query, section = f"{ticker} {request.question}", None
                matching = [item for item in matching if item.get("accession_number") in trusted]
                source_ids = {item["accession_number"] for item in matching}
                task_request = request
                if len(source_ids) == 1:
                    task_request = request.model_copy(update={"accession_number": next(iter(source_ids))})
                queries.append(prepare_query(task_request, ticker, year, query, section))
                if "supply chain" in request.question.casefold() and "business" in request.question.casefold():
                    queries.append(prepare_query(task_request, ticker, year,
                        f"{ticker} supplier dependency availability manufacturing concentration logistics disruption risk factors",
                        "Risk factors"))
    available_filings, xbrl_available = {}, {}
    for ticker in plan.companies:
        cik = supported_company(ticker).cik
        folder = ctx.financial.storage.resolve(f"facts/{cik}")
        xbrl_available[ticker] = any(folder.glob("*.json"))
        cache = f"cache/submissions/{cik}.json"
        available_filings[ticker] = []
        if ctx.financial.storage.exists(cache):
            try:
                sources = parse_submissions(ctx.financial.storage.read_json(cache), cik)
                latest = sorted(sources.values(), key=lambda source: source.filed, reverse=True)
                available_filings[ticker] = [{"accession": item.accession, "form": item.form, "report_end": item.report_end.isoformat(),
                    "filed": item.filed.isoformat()} for item in latest if not request.as_of or item.filed <= request.as_of][:10]
            except (AppError, ValueError, OSError):
                limitations.append(f"{ticker}: cached filing metadata is unavailable.")
        if plan.financial_tools and not xbrl_available[ticker]:
            limitations.append(f"{ticker}: XBRL snapshot is not cached; the SEC financial tool may fetch it if needed.")
    truncated = len(queries) > ctx.settings.max_retrieval_queries
    if truncated:
        limitations.append("The planned document queries exceed the retrieval-query budget.")
    return {"research_plan": plan, "fiscal_years": years, "retrieval_queries": queries[:ctx.settings.max_retrieval_queries],
            "retrieval_plan_truncated": truncated,
            "tool_tasks": prepare_tools(plan, request), "limitations": limitations, "errors": errors,
            "available_filings": available_filings, "xbrl_available": xbrl_available}
