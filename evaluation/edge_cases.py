"""Evaluate independent expected formula edge behavior using isolated synthetic SEC-format inputs."""
from decimal import Decimal
from datetime import date
from pathlib import Path
import json
from .fixtures import ROOT,offline_environment
from app.financial.metrics import CalculatedMetric,FinancialMetric
from app.financial.calculations import calculate,required_facts

def evaluate_edges(env):
    _,_,financial,_,_,_,_=env
    data=json.loads((ROOT/"evaluation/datasets/financial_calculation_cases.json").read_text(encoding="utf-8"))
    rows=[]
    for case in data["cases"]:
        change=case["change"]
        if change=="historical_cutoff":
            result=financial.metrics("AAPL",2026,[FinancialMetric.REVENUE],as_of=date(2024,1,1)).metrics[0]
            status=result.status;value=result.fact.value if result.fact else None;warnings=result.warnings
        else:
            metric=CalculatedMetric(case["metric"]);resolver=financial.resolver("AAPL",2026)
            period,_=resolver.period(2026,"FY")
            facts={(key,offset):resolver.resolve(key,2026+offset).fact for key,offset in required_facts(metric)}
            revenue=(FinancialMetric.REVENUE,0);capex=(FinancialMetric.CAPITAL_EXPENDITURE,0)
            if change=="zero_revenue":facts[revenue]=facts[revenue].model_copy(update={"value":Decimal(0)})
            elif change=="negative_revenue":facts[revenue]=facts[revenue].model_copy(update={"value":Decimal(-200)})
            elif change=="negative_capex":facts[capex]=facts[capex].model_copy(update={"value":Decimal(-20)})
            elif change=="missing_long_term_debt":facts[(FinancialMetric.LONG_TERM_DEBT,0)]=None
            elif change=="currency_mismatch":facts[revenue]=facts[revenue].model_copy(update={"currency":"EUR","unit":"EUR"})
            elif change=="quarterly_input":facts[revenue]=facts[revenue].model_copy(update={"fiscal_period":"Q2"})
            result=calculate(metric,"AAPL",period,facts)
            status=result.status;value=result.value;warnings=result.warnings
        expected=case["expected_value"]
        passed=status==case["expected_status"] and (value is None if expected is None else value is not None and abs(value-Decimal(expected))<=Decimal("0.00000001"))
        if case.get("expected_warning"):passed=passed and any(case["expected_warning"] in text for text in warnings)
        rows.append({"id":case["id"],"passed":passed,"status":status,"value":str(value) if value is not None else None})
    return rows

if __name__=="__main__":
    with offline_environment() as env:rows=evaluate_edges(env)
    output=ROOT/"evaluation/results/financial-edge-cases.json"
    output.parent.mkdir(parents=True,exist_ok=True);output.write_text(json.dumps(rows,indent=2)+"\n",encoding="utf-8")
    print(f"Financial edge cases: {sum(r['passed'] for r in rows)}/{len(rows)} passed")

