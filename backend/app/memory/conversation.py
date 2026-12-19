import re
from sqlalchemy import select

from app.agents.supervisor import make_plan
from app.models import Report, ResearchJob
from app.models.enums import ResearchStatus
from app.rag.query_processor import COMPANY_PATTERNS


def resolve_followup(db, conversation_id, request, settings):
    """Use verified prior claims to resolve references; retrieval is always fresh."""
    followup = re.search(r"\b(its|their|that|those|it|they|what about|how about|same|compare)\b",
                         request.question, re.I)
    if not followup:
        return request, None
    reports = db.scalars(select(Report.report_data).join(ResearchJob).where(
        ResearchJob.conversation_id == conversation_id,
        ResearchJob.status.in_([ResearchStatus.COMPLETED, ResearchStatus.PARTIAL])
    ).order_by(ResearchJob.created_at.desc(), ResearchJob.id.desc()).limit(settings.max_conversation_messages))
    previous = None
    for report in reports:
        claims = report.get("verified_claims", [])
        if claims:
            previous = claims
            break
    if not previous:
        return request, None
    tickers = set()
    years = set()
    metrics = set()
    limit = min(settings.max_conversation_context_tokens, settings.max_conversation_summary_chars, settings.max_retained_conversation_context)
    for claim in previous:
        if limit <= 0:
            return request, None
        compact = {key: claim.get(key) for key in ("company_ticker", "fiscal_year", "metric", "numeric_values", "citation_ids")}
        limit -= len(str(compact).encode())
        if limit < 0:
            return request, None
        if claim.get("company_ticker"):
            tickers.add(claim["company_ticker"])
        for value in claim.get("numeric_values", []):
            tickers.add(value["ticker"])
        if claim.get("fiscal_year"):
            years.add(claim["fiscal_year"])
        if claim.get("metric"):
            metrics.add(claim["metric"])
    mentioned = [ticker for ticker, pattern in COMPANY_PATTERNS.items() if re.search(pattern, request.question, re.I)]
    changes = {}
    comparison = re.search(r"\b(compare|versus|vs)\b", request.question, re.I)
    if not request.tickers:
        if comparison and len(mentioned) == 1 and len(tickers) == 1:
            changes["tickers"] = sorted(tickers | set(mentioned))
        elif not mentioned and len(tickers) == 1:
            changes["tickers"] = sorted(tickers)
    if request.fiscal_year is None and request.start_year is None and not re.search(r"(?:19|20)\d{2}", request.question):
        if len(years) == 1:
            changes["fiscal_year"] = next(iter(years))
    # Remove comparison cues before planning so default comparison metrics won't
    # be mistaken for metric names actually stated by the user.
    metric_question = re.sub(r"\b(compare|comparison|versus|vs)\b", "", request.question, flags=re.I)
    explicit_metric = bool(make_plan(request.model_copy(update={"question": metric_question})).metrics)
    # "Compare that" refers to the earlier specific metric.
    if not request.metrics and re.search(r"\b(compare|same|that)\b", request.question, re.I) and len(metrics) == 1:
        if not explicit_metric:
            changes["metrics"] = sorted(metrics)
    clarification = None
    if not request.tickers and not mentioned and len(tickers) > 1:
        clarification = "Which company in the previous research do you mean?"
    elif request.fiscal_year is None and request.start_year is None and len(years) > 1 and not re.search(r"(?:19|20)\d{2}", request.question):
        clarification = "Which fiscal year in the previous research do you mean?"
    elif (comparison and not request.metrics and re.search(r"\bthat\b", request.question, re.I)
          and len(metrics) > 1 and not explicit_metric):
        clarification = "Which previous financial metric should be compared?"
    return type(request).model_validate({**request.model_dump(), **changes}), clarification
