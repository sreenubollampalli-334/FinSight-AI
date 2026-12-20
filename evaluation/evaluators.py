"""Deterministic scorecards. Citation validity, coverage and support are separate."""
from decimal import Decimal
from math import log2
from urllib.parse import urlparse

TOLERANCE=Decimal("0.00000001")

def financial_checks(report, expected):
    actual={}
    for claim in report.verified_claims:
        for item in claim.numeric_values:
            if claim.metric:
                actual[(item.ticker,claim.metric,item.fiscal_year)]=(item.value,item.unit,str(item.period_end),claim.citation_ids)
    for point in report.historical_trends:
        if point.fact:
            fact=point.fact
            actual.setdefault((fact.ticker,fact.metric,fact.fiscal_year),(fact.value,fact.unit,str(fact.period_end),[]))
    results=[]
    for row in expected:
        key=(row["ticker"],row["metric"],row["fiscal_year"])
        value=actual.get(key)
        sources=[c for c in report.citations if c.ticker==row["ticker"] and c.fiscal_year==row["fiscal_year"] and c.accession_number==row["accession"] and str(c.period_end)==row["period_end"]]
        match=bool(value and value[0] is not None and abs(value[0]-Decimal(row["value"]))<=TOLERANCE and
                   value[1]==row["unit"] and value[2]==row["period_end"] and sources)
        results.append({"metric":row["metric"],"ticker":row["ticker"],"year":row["fiscal_year"],
                        "expected":row["value"],"actual":str(value[0]) if value else None,"correct":match})
    return results

def citation_checks(report, evidence, *, synthetic, scenario=None, topic=None):
    citations={c.citation_id:c for c in report.citations}
    known={e.evidence_id:e for e in evidence}
    valid=0
    for c in citations.values():
        url=urlparse(c.source_url)
        okay=url.scheme=="https" and url.hostname in {"www.sec.gov","sec.gov"} and c.ticker in report.companies and c.accession_number.replace("-","") in url.path
        if c.evidence_id:
            item=known.get(c.evidence_id)
            okay=okay and bool(item and item.source_url==c.source_url and item.ticker==c.ticker and item.accession_number==c.accession_number and item.fiscal_year==c.fiscal_year and item.period_end==c.period_end)
        valid+=bool(okay)
    covered=0; supported=0; judged=0
    for claim in report.verified_claims:
        refs=[citations.get(k) for k in claim.citation_ids]
        covered+=bool(refs and all(refs))
        if not claim.tool_result_ids and synthetic:
            judged+=1
            supported+=bool(refs and all(refs) and any(c.supporting_excerpt==claim.text and (not topic or topic in claim.text.casefold()) for c in refs if c))
    rejection_expected=scenario in {"reject_claim","invalid_citation"}
    return {"citation_count":len(citations),"valid_citations":valid,"claim_count":len(report.verified_claims),
            "covered_claims":covered,"human_labeled_claims":judged,"supported_labeled_claims":supported,
            "rejection_expected":rejection_expected,"rejection_correct":rejection_expected and not report.verified_claims}

def score_ranking(retrieved, relevant, k):
    retrieved=list(dict.fromkeys(retrieved))[:k]; relevant=set(relevant)
    if not relevant:return {"hit":None,"precision":None,"recall":None,"mrr":None,"ndcg":None}
    scores=[int(item in relevant) for item in retrieved]; hits=sum(scores)
    dcg=sum(score/log2(i+2) for i,score in enumerate(scores))
    ideal=sum(1/log2(i+2) for i in range(min(k,len(relevant))))
    return {"hit":int(hits>0),"precision":hits/k,"recall":hits/len(relevant),
            "mrr":next((1/(i+1) for i,score in enumerate(scores) if score),0),"ndcg":dcg/ideal}

