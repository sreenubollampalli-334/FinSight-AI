from copy import deepcopy
from datetime import date
from decimal import Decimal
import json
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient

from app.config import Settings, get_settings
from app.core.exceptions import AppError
from app.database.session import get_db
from app.financial.calculations import calculate
from app.financial.fact_resolver import FactResolver
from app.financial.metrics import CalculatedMetric as Ratio, FinancialMetric as Metric, METRICS
from app.financial.xbrl_parser import parse_company_facts, parse_submissions
from app.main import app
from app.auth.dependencies import current_user
from app.models import User
from app.models.enums import UserRole
from app.schemas.financial import CompareRequest
from app.schemas.rag import RagRequest
from app.services.companies import supported_company
from app.services.financial_service import FinancialService, get_financial_service
from app.services.rag_service import RagService
from app.services.storage import LocalStorage
from app.tools.financial_tools import build_financial_tools


AAPL_CIK = "0000320193"
MSFT_CIK = "0000789019"
AS_OF = date(2026, 12, 1)


def fixture_data(cik, month, unit="USD"):
    prior_start = f"2024-{month:02d}-01"
    prior_end = f"2025-{month - 1:02d}-30"
    start = f"2025-{month:02d}-01"
    end = f"2026-{month - 1:02d}-30"
    prior_filed = f"2025-{month:02d}-20"
    filed = f"2026-{month:02d}-20"
    amended = f"2026-{month:02d}-25"
    old, new, amendment = (f"{cik}-25-000001", f"{cik}-26-000001", f"{cik}-26-000002")
    filings = [(old, "10-K", prior_filed, prior_end), (new, "10-K", filed, end),
               (amendment, "10-K/A", amended, end)]
    taxonomy = {}

    def add(tag, value, accession, report_end, filing_date, fy, begin=None, form="10-K", fp="FY", currency=unit):
        row = dict(val=value, accn=accession, end=report_end, filed=filing_date, fy=fy, fp=fp, form=form)
        if begin:
            row["start"] = begin
        taxonomy.setdefault(tag, {"units": {}})["units"].setdefault(currency, []).append(row)

    duration = {
        "SalesRevenueNet": (100, 120), "NetIncomeLoss": (20, 30), "GrossProfit": (40, 60),
        "OperatingIncomeLoss": (25, 40), "NetCashProvidedByUsedInOperatingActivities": (35, 50),
        "PaymentsToAcquirePropertyPlantAndEquipment": (10, -12),
    }
    instant = {
        "Assets": (180, 220), "Liabilities": (100, 120), "AssetsCurrent": (60, 90),
        "LiabilitiesCurrent": (30, 45), "StockholdersEquity": (80, 100),
        "CashAndCashEquivalentsAtCarryingValue": (15, 20), "ShortTermBorrowings": (7, 10),
        "LongTermDebt": (30, 40), "LongTermDebtCurrent": (4, 5), "LongTermDebtNoncurrent": (26, 35),
        "CommercialPaper": (2, 3),
    }
    for tag, (previous, current) in duration.items():
        add(tag, previous, old, prior_end, prior_filed, 2025, prior_start)
        add(tag, current, new, end, filed, 2026, start)
    for tag, (previous, current) in instant.items():
        add(tag, previous, old, prior_end, prior_filed, 2025)
        add(tag, current, new, end, filed, 2026)
    add("EarningsPerShareBasic", 2.35, new, end, filed, 2026, start, currency=f"{unit}/shares")
    # A later filing restates last year's revenue; amendment restates the current year.
    add("SalesRevenueNet", 110, new, prior_end, filed, 2026, prior_start)
    add("SalesRevenueNet", 125, amendment, end, amended, 2026, start, "10-K/A")
    add("SalesRevenueNet", 125, amendment, end, amended, 2026, start, "10-K/A")
    if month == 10:
        quarterly = f"{cik}-26-000003"
        filings.append((quarterly, "10-Q", "2026-04-20", "2026-03-31"))
        add("SalesRevenueNet", 30, quarterly, "2026-03-31", "2026-04-20", 2026, "2026-01-01", "10-Q", "Q2")
        add("SalesRevenueNet", 55, quarterly, "2026-03-31", "2026-04-20", 2026, start, "10-Q", "Q2")
        add("AssetsCurrent", 75, quarterly, "2026-03-31", "2026-04-20", 2026, form="10-Q", fp="Q2")
    data = {"cik": int(cik), "facts": {"us-gaap": taxonomy, "dei": {}}}
    submissions = {"cik": cik, "filings": {"recent": {
        "accessionNumber": [f[0] for f in filings], "form": [f[1] for f in filings],
        "filingDate": [f[2] for f in filings], "reportDate": [f[3] for f in filings],
        "primaryDocument": ["annual.htm"] * len(filings),
    }}}
    return data, submissions


def resolver_for(data, submissions, ticker="AAPL", as_of=AS_OF):
    company = supported_company(ticker)
    snapshot = parse_company_facts(json.dumps(data).encode(), company.cik)
    return FactResolver(company, snapshot, parse_submissions(submissions, company.cik), as_of)


@pytest.fixture
def local_service(tmp_path):
    storage = LocalStorage(tmp_path)
    sec = Mock()
    for cik, month in ((AAPL_CIK, 10), (MSFT_CIK, 7)):
        facts, submissions = fixture_data(cik, month)
        storage.write_json(f"facts/{cik}/2026-11-30.json", facts)
        storage.write_json(f"cache/submissions/{cik}.json", submissions)
    service = FinancialService(storage, sec)
    return service


def test_registry_alternative_tags_and_decimals():
    facts, submissions = fixture_data(AAPL_CIK, 10)
    assert "SalesRevenueNet" in METRICS[Metric.REVENUE].tags
    snapshot = parse_company_facts(json.dumps(facts).encode(), AAPL_CIK)
    assert len([f for f in snapshot.facts[Metric.REVENUE] if f.value == 125]) == 1
    resolved = resolver_for(facts, submissions).resolve(Metric.EARNINGS_PER_SHARE, 2026)
    assert resolved.fact.value == Decimal("2.35") and resolved.fact.unit == "USD/shares"
    assert resolved.fact.model_dump(mode="json")["value"] == "2.35"
    with pytest.raises(AppError):
        parse_company_facts(json.dumps(facts).encode(), MSFT_CIK)


def test_restatement_and_as_of_selection():
    facts, submissions = fixture_data(AAPL_CIK, 10)
    resolver = resolver_for(facts, submissions)
    current = resolver.resolve(Metric.REVENUE, 2026).fact
    previous = resolver.resolve(Metric.REVENUE, 2025).fact
    assert current.value == Decimal(125) and current.form_type == "10-K/A"
    assert previous.value == Decimal(110) and previous.fiscal_year == 2025 and previous.filing_fiscal_year == 2026
    old = resolver_for(facts, submissions, as_of=date(2025, 12, 1)).resolve(Metric.REVENUE, 2025)
    assert old.fact.value == Decimal(100)
    assert resolver_for(facts, submissions, as_of=date(2026, 10, 22)).resolve(Metric.REVENUE, 2026).fact.value == Decimal(120)
    assert resolver_for(facts, submissions, as_of=date(2026, 8, 1)).resolve(Metric.REVENUE, 2026).status == "insufficient_data"


def test_annual_quarterly_and_instant_isolation():
    facts, submissions = fixture_data(AAPL_CIK, 10)
    resolver = resolver_for(facts, submissions)
    quarter = resolver.resolve(Metric.REVENUE, 2026, "Q2").fact
    assert quarter.value == Decimal(30) and quarter.period_start == date(2026, 1, 1)
    assert resolver.resolve(Metric.CURRENT_ASSETS, 2026, "Q2").fact.period_start is None
    assert resolver.resolve(Metric.REVENUE, 2026).fact.form_type == "10-K/A"
    assert resolver.resolve(Metric.REVENUE, 2027).status == "insufficient_data"


def test_invalid_units_conflicting_facts_and_source_consistency():
    facts, submissions = fixture_data(AAPL_CIK, 10)
    gaap = facts["facts"]["us-gaap"]
    revenue = gaap["SalesRevenueNet"]["units"]
    conflicting = dict(next(row for row in revenue["USD"] if row["form"] == "10-K/A"), val=126)
    revenue["EUR"] = [conflicting]
    assert resolver_for(facts, submissions).resolve(Metric.REVENUE, 2026).status == "ambiguous_data"
    revenue.pop("EUR")
    revenue["USD"].append(conflicting)
    assert resolver_for(facts, submissions).resolve(Metric.REVENUE, 2026).status == "ambiguous_data"
    revenue["USD"].pop()
    for row in revenue["USD"]:
        if row["form"] == "10-K/A":
            row["filed"] = "2026-10-26"
    assert resolver_for(facts, submissions).resolve(Metric.REVENUE, 2026).fact.value == Decimal(120)
    gaap["EarningsPerShareBasic"]["units"]["USD"] = gaap["EarningsPerShareBasic"]["units"].pop("USD/shares")
    assert resolver_for(facts, submissions).resolve(Metric.EARNINGS_PER_SHARE, 2026).status == "insufficient_data"


def test_dei_focus_conflict_excludes_filing():
    facts, submissions = fixture_data(AAPL_CIK, 10)
    facts["facts"]["dei"]["DocumentFiscalYearFocus"] = {"units": {"pure": [{
        "accn": f"{AAPL_CIK}-26-000002", "filed": "2026-10-25", "form": "10-K/A", "val": 2027,
    }]}}
    assert resolver_for(facts, submissions).resolve(Metric.REVENUE, 2026).fact.value == Decimal(120)


def test_ratios_and_nonoverlapping_debt(local_service):
    results = {item.metric: item for item in local_service.ratios("AAPL", 2026).ratios}
    assert results[Ratio.NET_PROFIT_MARGIN].value == Decimal(24)
    assert results[Ratio.GROSS_MARGIN].value == Decimal(48)
    assert results[Ratio.OPERATING_MARGIN].value == Decimal(32)
    assert results[Ratio.CURRENT_RATIO].value == Decimal(2)
    assert results[Ratio.DEBT_TO_EQUITY].value == Decimal("0.5")
    assert "commercial_paper" not in results[Ratio.DEBT_TO_EQUITY].input_facts
    assert "current_portion_long_term_debt" not in results[Ratio.DEBT_TO_EQUITY].input_facts
    assert results[Ratio.FREE_CASH_FLOW].value == Decimal(38)
    assert results[Ratio.FREE_CASH_FLOW].warnings
    assert results[Ratio.RETURN_ON_ASSETS].value == Decimal(15)
    assert round(results[Ratio.RETURN_ON_EQUITY].value, 2) == Decimal("33.33")
    assert round(results[Ratio.REVENUE_GROWTH].value, 2) == Decimal("13.64")
    assert all(item.source_citations for item in results.values())


def test_missing_zero_negative_and_incompatible_inputs(local_service):
    resolver = local_service.resolver("AAPL", 2026)
    period, _ = resolver.period(2026, "FY")
    revenue, income = resolver.resolve(Metric.REVENUE, 2026).fact, resolver.resolve(Metric.NET_INCOME, 2026).fact
    available = {(Metric.REVENUE, 0): revenue.model_copy(update={"value": Decimal(0)}), (Metric.NET_INCOME, 0): income}
    assert calculate(Ratio.NET_PROFIT_MARGIN, "AAPL", period, available).status == "invalid_inputs"
    available[(Metric.REVENUE, 0)] = revenue.model_copy(update={"value": Decimal(-125)})
    result = calculate(Ratio.NET_PROFIT_MARGIN, "AAPL", period, available)
    assert result.status == "completed" and result.warnings
    available[(Metric.REVENUE, 0)] = revenue.model_copy(update={"unit": "EUR", "currency": "EUR"})
    assert calculate(Ratio.NET_PROFIT_MARGIN, "AAPL", period, available).status == "invalid_inputs"
    available[(Metric.REVENUE, 0)] = revenue.model_copy(update={"period_end": date(2026, 9, 29)})
    assert calculate(Ratio.NET_PROFIT_MARGIN, "AAPL", period, available).status == "incompatible_periods"
    assert calculate(Ratio.RETURN_ON_ASSETS, "AAPL", period, {(Metric.NET_INCOME, 0): income}).status == "insufficient_data"
    debt = resolver.resolve(Metric.LONG_TERM_DEBT, 2026).fact
    commercial = resolver.resolve(Metric.COMMERCIAL_PAPER, 2026).fact
    assert calculate(Ratio.DEBT_TO_EQUITY, "AAPL", period, {(Metric.LONG_TERM_DEBT, 0): debt,
        (Metric.COMMERCIAL_PAPER, 0): commercial}).status == "insufficient_data"
    equity = resolver.resolve(Metric.STOCKHOLDERS_EQUITY, 2026).fact.model_copy(update={"value": Decimal(-100)})
    short = resolver.resolve(Metric.SHORT_TERM_DEBT, 2026).fact
    negative = calculate(Ratio.DEBT_TO_EQUITY, "AAPL", period, {(Metric.LONG_TERM_DEBT, 0): debt,
        (Metric.SHORT_TERM_DEBT, 0): short, (Metric.STOCKHOLDERS_EQUITY, 0): equity})
    assert negative.value == Decimal("-0.5") and negative.warnings


def test_comparison_and_trends(local_service):
    comparison = local_service.compare(CompareRequest(tickers=["AAPL", "MSFT"], fiscal_year=2026))
    assert len(comparison.comparisons) == 9
    revenue = comparison.comparisons[0]
    assert revenue.difference == Decimal(0) and revenue.period_aligned is False and revenue.limitations
    with pytest.raises(AppError):
        local_service.compare(CompareRequest(tickers=["GOOG", "GOOGL"], fiscal_year=2026))
    trend = local_service.trend("AAPL", Metric.REVENUE, 2024, 2026)
    assert [point.value for point in trend.points] == [None, Decimal(110), Decimal(125)]
    assert trend.points[1].year_over_year_growth.status == "insufficient_data"
    assert trend.points[2].year_over_year_growth.status == "completed"
    local_service.sec.company_facts.assert_not_called()


def test_comparison_rejects_currency_mismatch(local_service):
    facts, submissions = fixture_data(MSFT_CIK, 7, unit="EUR")
    local_service.storage.write_json(f"facts/{MSFT_CIK}/2026-11-30.json", facts)
    result = local_service.compare(CompareRequest(tickers=["AAPL", "MSFT"], fiscal_year=2026, metrics=[Metric.REVENUE]))
    entry = result.comparisons[0]
    assert entry.status == "incompatible_units" and entry.difference is None


def test_tools_and_deterministic_rag(local_service):
    tools = {tool.name: tool for tool in build_financial_tools(local_service)}
    assert len(tools) == 12
    metric = tools["get_financial_metric"].invoke({"ticker": "AAPL", "fiscal_year": 2026, "metric": "revenue"})
    assert metric["metrics"][0]["fact"]["value"] == "125"
    ratio = tools["calculate_gross_margin"].invoke({"ticker": "AAPL", "fiscal_year": 2026})
    assert Decimal(ratio["value"]) == Decimal(48) and ratio["source_citations"]
    retrieval, llm = Mock(), Mock()
    service = RagService(Settings(_env_file=None), retrieval, llm, local_service)
    answer = service.query(None, RagRequest(question="Calculate Apple's net profit margin", ticker="AAPL", fiscal_year=2026))
    assert answer.status == "completed" and answer.model_id is None and answer.financial_evidence[0].value == Decimal(24)
    retrieval.search.assert_not_called()
    llm.generate.assert_not_called()
    assert answer.citations == [] and answer.financial_evidence[0].source_citations


def test_financial_api_validation(local_service):
    settings = Settings(_env_file=None, ai_enabled=True, app_env="development")
    app.dependency_overrides[get_db] = lambda: None
    app.dependency_overrides[get_settings] = lambda: settings
    app.dependency_overrides[get_financial_service] = lambda: local_service
    try:
        app.dependency_overrides[current_user] = lambda: User(role=UserRole.ADMIN)
        with TestClient(app, client=("127.0.0.1", 50000)) as client:
            response = client.get("/api/financial/AAPL/metrics?fiscal_year=2026&metric=revenue")
            assert response.status_code == 200 and response.json()["metrics"][0]["fact"]["value"] == "125"
            assert client.get("/api/financial/AAPL/ratios?fiscal_year=2026").status_code == 200
            assert client.get("/api/financial/AAPL/trends?metric=revenue&start_year=2024&end_year=2026").status_code == 200
            assert client.post("/api/financial/compare", json={"tickers": ["AAPL", "MSFT"], "fiscal_year": 2026}).status_code == 200
            assert client.get("/api/financial/AAPL/metrics?fiscal_year=2026&metric=invalid").status_code == 422
            assert client.get("/api/financial/AAPL/trends?metric=revenue&start_year=2026&end_year=2024").status_code == 422
            settings.ai_enabled = False
            assert client.get("/api/financial/AAPL/metrics?fiscal_year=2026").status_code == 403
    finally:
        app.dependency_overrides.clear()
