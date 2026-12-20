"""Versioned evaluation specifications. Ground truth is authored independently of production code."""
import json
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).parent
D = Decimal
METRICS = ["revenue", "net_income", "gross_profit", "operating_income", "total_assets",
           "total_liabilities", "current_assets", "current_liabilities", "operating_cash_flow", "capital_expenditure"]
# Synthetic numbers are invented for robustness, never presented as SEC facts.
FIXTURE = {
    "AAPL": {2024: [140, 18, 56, 35, 230, 100, 70, 35, 55, 16],
             2025: [160, 20, 64, 40, 260, 110, 80, 40, 65, 18],
             2026: [200, 30, 80, 50, 300, 120, 90, 45, 70, 20]},
    "MSFT": {2024: [280, 70, 168, 84, 450, 150, 110, 55, 98, 42],
             2025: [320, 80, 192, 96, 500, 180, 130, 65, 112, 48],
             2026: [400, 100, 240, 120, 600, 200, 160, 80, 140, 60]},
}
# Independently transcribed tagged amounts from cached SEC companyfacts entries
# for the exact 2026 annual filings; accession and period are fixed below.
SEC = {
    "AAPL": {"accession": "0000320193-26-000026", "period_end": "2026-09-26",
             "revenue": "478834000000", "net_income": "132175000000", "gross_profit": "233602000000",
             "operating_income": "158063000000", "total_assets": "404548000000", "total_liabilities": "292455000000",
             "current_assets": "173857000000", "current_liabilities": "169915000000",
             "operating_cash_flow": "145097000000", "capital_expenditure": "9041000000"},
    "MSFT": {"accession": "0001193125-26-323660", "period_end": "2026-06-30",
             "revenue": "331839000000", "net_income": "133749000000", "gross_profit": "225465000000",
             "operating_income": "155237000000", "total_assets": "758376000000", "total_liabilities": "315989000000",
             "current_assets": "207710000000", "current_liabilities": "168825000000",
             "operating_cash_flow": "182935000000", "capital_expenditure": "115948000000"},
}
NAMES = {"AAPL": "Apple", "MSFT": "Microsoft"}
RATIOS = ["revenue_growth", "net_profit_margin", "gross_margin", "operating_margin", "current_ratio",
          "free_cash_flow", "return_on_assets", "return_on_equity", "debt_to_equity_ratio"]
def ratio(ticker, metric, year=2026):
    values = dict(zip(METRICS, map(D, FIXTURE[ticker][year])))
    prev = dict(zip(METRICS, map(D, FIXTURE[ticker][year-1])))
    equity = values["total_assets"]-values["total_liabilities"]
    prior_equity = prev["total_assets"]-prev["total_liabilities"]
    formulas = {
        "revenue_growth": (values["revenue"]-prev["revenue"])*100/prev["revenue"],
        "net_profit_margin": values["net_income"]*100/values["revenue"],
        "gross_margin": values["gross_profit"]*100/values["revenue"],
        "operating_margin": values["operating_income"]*100/values["revenue"],
        "current_ratio": values["current_assets"]/values["current_liabilities"],
        "free_cash_flow": values["operating_cash_flow"]-values["capital_expenditure"],
        "return_on_assets": values["net_income"]*200/(values["total_assets"]+prev["total_assets"]),
        "return_on_equity": values["net_income"]*200/(equity+prior_equity),
        "debt_to_equity_ratio": D(30 if ticker=="AAPL" else 60)/equity,
    }
    return str(formulas[metric])

def expected(ticker, metric, year=2026, mode="offline"):
    if mode=="live":
        row = SEC[ticker]
        value = row.get(metric)
        if metric=="net_profit_margin":
            value = str(D(row["net_income"])*100/D(row["revenue"]))
        elif metric=="free_cash_flow":
            value = str(D(row["operating_cash_flow"])-D(row["capital_expenditure"]))
        accession, end = row["accession"],row["period_end"]
    else:
        value = str(FIXTURE[ticker][year][METRICS.index(metric)]) if metric in METRICS else ratio(ticker,metric,year)
        accession = f"{'0000320193' if ticker=='AAPL' else '0000789019'}-{year%100:02d}-000091"
        end = f"{year}-09-30" if ticker=="AAPL" else f"{year}-06-30"
    unit = "ratio" if metric in ["current_ratio","debt_to_equity_ratio"] else "%" if metric in RATIOS and metric!="free_cash_flow" else "USD"
    return {"ticker":ticker,"metric":metric,"fiscal_year":year,"value":value,"unit":unit,"period_end":end,"accession":accession}

CASES=[]
def add(category, question, tickers, intent, metrics=(), values=(), status="completed", mode="offline", provider=False, **extra):
    CASES.append({"id":f"FSA-{len(CASES)+1:03d}","category":category,"question":question,
                  "tickers":tickers,"fiscal_year":2026,"expected_intent":intent,"expected_metrics":list(metrics),
                  "expected_values":list(values),"expected_status":status,"mode":mode,
                  "requires_live_ai":provider,"data_requirement":"SEC annual filing and snapshot" if mode=="live" else "isolated synthetic filing, XBRL and mocked provider fixtures",
                  "criteria":["status","routing","company","metric","values and source period where specified","citation reference validity"],**extra})
# 20 direct metrics, 10 actual SEC facts and 10 synthetic cases.
for ticker in NAMES:
    for metric in METRICS[:5]:
        add("financial_metric",f"What was {NAMES[ticker]}'s {metric.replace('_',' ')} in fiscal year 2026?",
            [ticker],"financial_metric",[metric],[expected(ticker,metric,mode="live")],mode="live")
    for metric in METRICS[5:]:
        add("financial_metric",f"Report {NAMES[ticker]}'s {metric.replace('_',' ')} for FY 2026.",
            [ticker],"financial_metric",[metric],[expected(ticker,metric)])
# 20 calculations including all nine formulas and actual verified SEC ratios.
for ticker in NAMES:
    for metric in RATIOS[:8]:
        add("financial_calculation",f"Calculate {NAMES[ticker]} {metric.replace('_',' ')} FY 2026.",
            [ticker],"financial_calculation",[metric],[expected(ticker,metric)])
    add("financial_calculation",f"Calculate {NAMES[ticker]} debt to equity ratio FY 2026.",
        [ticker],"financial_calculation",["debt_to_equity_ratio"],[expected(ticker,"debt_to_equity_ratio")])
    add("financial_calculation",f"Compute {NAMES[ticker]} net profit margin from its annual FY 2026 filing.",
        [ticker],"financial_calculation",["net_profit_margin"],[expected(ticker,"net_profit_margin",mode="live")],mode="live")
# 15 qualitative cases, manual fixture relevance topics and two real provider cases.
topics=["supplier disruption","cybersecurity incidents","foreign exchange","competition","regulatory compliance","product quality"]
for ticker in NAMES:
    for topic in topics:
        add("qualitative",f"What risks does {NAMES[ticker]}'s FY 2026 annual filing discuss about {topic}?",
            [ticker],"qualitative_research",provider=False,evidence_topic=topic,expected_evidence=[f"{ticker}-2026-{topic}"])
add("qualitative","What are Apple's major business and supply-chain risks in FY 2026?",["AAPL"],"qualitative_research",mode="live",provider=True,expected_evidence=["Risk factors; manually review evidence excerpts"])
add("qualitative","What are Microsoft's major business and cybersecurity risks in FY 2026?",["MSFT"],"qualitative_research",mode="live",provider=True,expected_evidence=["Risk factors; manually review evidence excerpts"])
add("qualitative","Analyze Apple FY 2026 financial performance and supplier risks.",["AAPL"],"mixed_research",["revenue"],[expected("AAPL","revenue")],evidence_topic="supplier disruption",expected_evidence=["AAPL-2026-supplier disruption"])
# 15 comparisons (13 synthetic, two grounded in actual SEC facts).
for metric in METRICS[:8]+RATIOS[:5]:
    add("comparison",f"Compare Apple and Microsoft {metric.replace('_',' ')} in FY 2026.",["AAPL","MSFT"],"company_comparison",[metric],[expected(t,metric) for t in NAMES])
for metric in ("revenue","free_cash_flow"):
    add("comparison",f"Compare Microsoft with Apple for annual FY 2026 {metric.replace('_',' ')}.",["MSFT","AAPL"],"company_comparison",[metric],[expected(t,metric,mode="live") for t in NAMES],mode="live")
# 10 historical trends.
for ticker in NAMES:
    for metric in METRICS[:5]:
        add("historical_trend",f"Show {NAMES[ticker]} historical {metric.replace('_',' ')} trend from 2024 to 2026.",[ticker],"historical_trend",[metric],
            [expected(ticker,metric,year) for year in (2024,2025,2026)],fiscal_year=None,start_year=2024,end_year=2026)
# 10 follow-ups with context from a prior verified synthetic report.
for ticker in NAMES:
    for metric in ["net_profit_margin","gross_margin","operating_margin","current_ratio","free_cash_flow"]:
        add("follow_up",f"What about its {metric.replace('_',' ')}?",[ticker],"financial_calculation",[metric],[expected(ticker,metric)],
            previous_question=f"What was {NAMES[ticker]}'s revenue in FY 2026?",previous_ticker=ticker,request_tickers=[],request_year=None)
# 10 ambiguity/error scenarios. Expected behavior is explicitly defined.
for q,tickers,intent,status,extra in [
 ("What is the revenue?",[],"clarification_required","clarification_required",{"request_year":None}),
 ("Compare Apple and Microsoft and NVIDIA revenue in FY 2026.",[],"clarification_required","clarification_required",{"request_tickers":[]}),
 ("Predict Apple revenue in fiscal year 2099.",["AAPL"],"unsupported_question","insufficient_evidence",{"request_year":None}),
 ("Write a poem about Microsoft.",["MSFT"],"unsupported_question","insufficient_evidence",{}),
 ("What are Apple's risks in FY 2026?",["AAPL"],"qualitative_research","insufficient_evidence",{"scenario":"missing_evidence"}),
 ("What are Microsoft's risks in FY 2026?",["MSFT"],"qualitative_research","insufficient_evidence",{"scenario":"reject_claim"}),
 ("What are Apple's risks from FY 2026?",["AAPL"],"qualitative_research","insufficient_evidence",{"scenario":"invalid_citation"}),
 ("What is Apple revenue for FY 2026 as of 2024-01-01?",["AAPL"],"financial_metric","insufficient_evidence",{"scenario":"as_of","request_as_of":"2024-01-01","expected_metrics":["revenue"]}),
 ("Explain Apple's cybersecurity risks in FY 2026.",["AAPL"],"qualitative_research","failed",{"scenario":"provider_error"}),
 ("What are the company risks?",[],"clarification_required","clarification_required",{"request_year":None}),
]:
    add("robustness",q,tickers,intent,status=status,**extra)

if __name__=="__main__":
    assert len(CASES)==100
    (ROOT/"financial_research_cases.json").write_text(json.dumps({"version":"1.0.0","cases":CASES},indent=2)+"\n",encoding="utf-8")

