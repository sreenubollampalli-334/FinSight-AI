"""Run isolated offline evaluations or explicitly budgeted local live evaluations."""
import argparse
from contextlib import contextmanager
from datetime import datetime, timezone
from decimal import Decimal
import csv
import json
from pathlib import Path
from statistics import mean, median
import subprocess
from time import monotonic
from uuid import uuid4

from .fixtures import ROOT, offline_environment, FixtureModel
from .evaluators import citation_checks,financial_checks,score_ranking
from app.config import get_settings
from app.core.exceptions import AppError
from app.database.session import SessionLocal
from app.llm.factory import create_llm
from app.memory.conversation import resolve_followup
from app.models import Conversation, ResearchJob, Report, User
from app.models.enums import ResearchStatus
from app.rag.dependencies import get_ai_service
from app.rag.embeddings import create_embeddings
from app.rag.hybrid_search import HybridSearch
from app.schemas.rag import SearchRequest,RagRequest
from app.schemas.research import ResearchRequest
from app.services.financial_service import get_financial_service
from app.services.rag_service import RagService
from app.workflows.context import RunContext
from app.workflows.graph import run_research

DATASET=ROOT/"evaluation/datasets/financial_research_cases.json"
class Limit:
    def __init__(self,model,embedding,seconds):
        self.model=0; self.embedding=0; self.max_model=model;self.max_embedding=embedding
        self.end=monotonic()+seconds
    def reserve(self,kind):
        if monotonic()>=self.end:raise AppError(504,"EVALUATION_DEADLINE","Evaluation deadline reached")
        if getattr(self,kind)>=getattr(self,"max_"+kind):raise AppError(429,"EVALUATION_BUDGET","Evaluation budget reached")
        setattr(self,kind,getattr(self,kind)+1)
class LimitedModel:
    def __init__(self,provider,limit):self.provider=provider;self.model_id=provider.model_id;self.limit=limit
    def generate(self,messages,schema):
        self.limit.reserve("model");return self.provider.generate(messages,schema)
class LimitedEmbedding:
    def __init__(self,provider,limit,context=None):self.provider=provider;self.provider_id=provider.provider_id;self.model_id=provider.model_id;self.limit=limit;self.context=context
    def embed_query(self,text):
        self.limit.reserve("embedding")
        if self.context:self.context.reserve_model("embedding")
        return self.provider.embed_query(text)

@contextmanager
def live_environment(limit):
    settings=get_settings().model_copy(update={"ai_retry_limit":0,"ai_timeout_seconds":min(25,get_settings().ai_timeout_seconds)})
    ai=get_ai_service()
    yield settings,SessionLocal,get_financial_service(),ai.search,ai.store.records(),{},None

def build_request(case):
    data={"question":case["question"],"tickers":case.get("request_tickers",case["tickers"]),
        "fiscal_year":case.get("request_year",case.get("fiscal_year"))}
    for key in ("start_year","end_year"):
        if case.get(key):data[key]=case[key]
    if case.get("request_as_of"):data["as_of"]=case["request_as_of"]
    if case.get("scenario")=="missing_evidence":data["section"]="Nonexistent section"
    if case.get("expected_intent")=="mixed_research":data["metrics"]=case["expected_metrics"]
    return ResearchRequest.model_validate(data)

def fresh_context(env,case,limit):
    settings,sessions,financial,search,records,_,provider=env
    scenario=case.get("scenario")
    if case["mode"]=="offline":
        model=FixtureModel(scenario)
        context=RunContext(settings,sessions,financial=financial,llm=model,
                           documents=[r.metadata for r in records if scenario!="missing_evidence"])
        from app.workflows.context import BudgetedEmbeddings
        context._search=HybridSearch(settings,search.store,BudgetedEmbeddings(context,provider),keyword=search.keyword)
        return context
    budget_settings=settings.model_copy(update={"max_research_seconds":max(0.1,min(settings.max_research_seconds,limit.end-monotonic()))})
    ctx=RunContext(budget_settings,sessions,financial=financial,llm=LimitedModel(create_llm(budget_settings),limit),
                   documents=[r.metadata for r in records])
    ctx._search=HybridSearch(budget_settings,search.store,LimitedEmbedding(create_embeddings(budget_settings),limit,ctx),keyword=search.keyword)
    return ctx

def resolve_context(case,request,env,limit):
    if case["category"]!="follow_up":return request
    settings,sessions,_,_,_,_,_=env
    prior=ResearchRequest(question=case["previous_question"],tickers=[case["previous_ticker"]],fiscal_year=2026)
    prior_report=run_research(str(uuid4()),prior,fresh_context(env,case,limit))["final_report"]
    with sessions() as db:
        user=User(email=f"{uuid4()}@eval.invalid",full_name="Synthetic evaluation",password_hash="disabled")
        db.add(user);db.flush();conv=Conversation(user_id=user.id,title="Evaluation")
        db.add(conv);db.flush();job=ResearchJob(user_id=user.id,conversation_id=conv.id,question=prior.question,status=ResearchStatus.COMPLETED)
        db.add(job);db.flush();db.add(Report(research_id=job.id,report_data=prior_report.model_dump(mode="json"),model_id="fixture",schema_version="1.0"));db.commit()
        result,_=resolve_followup(db,conv.id,request,settings)
        return result

def execute(case,env,limit):
    started=monotonic()
    ctx=fresh_context(env,case,limit)
    try:
        request=resolve_context(case,build_request(case),env,limit)
        state=run_research(case["id"],request,ctx)
        report=state["final_report"]
        values=financial_checks(report,case["expected_values"])
        citations=citation_checks(report,state.get("retrieved_evidence",[]),synthetic=case["mode"]=="offline",scenario=case.get("scenario"),topic=case.get("evidence_topic"))
        intent=report.research_intent==case["expected_intent"]
        company=set(report.companies)==set(case["tickers"]) if case["expected_intent"] not in {"clarification_required","unsupported_question"} else True
        status=report.status==case["expected_status"]
        checks={"routing":intent,"company":company,"status":status,"financial":all(x["correct"] for x in values),
                "metrics":case["expected_status"]!="completed" or set(case["expected_metrics"])<=set(c.metric for c in report.verified_claims if c.metric),
                "citation_validity":citations["valid_citations"]==citations["citation_count"],
                "citation_coverage":citations["covered_claims"]==citations["claim_count"],
                "qualitative_support":citations["supported_labeled_claims"]==citations["human_labeled_claims"]}
        errors=state.get("errors",[])
        blocked=case["mode"]=="live" and any("RATE_LIMIT" in e or "BUDGET" in e or "DEADLINE" in e or "AUTH" in e or "ACCESS_DENIED" in e for e in errors)
        outcome="provider_blocked" if blocked else "passed" if all(checks.values()) else "failed"
        if case["requires_live_ai"] and outcome=="passed":outcome="review_required"
        row = {"id":case["id"],"category":case["category"],"outcome":outcome,"report_status":report.status,
                "checks":checks,"financial":values,"citations":citations,"statistics":report.execution_statistics.model_dump(),
                "errors":errors,"duration_ms":round((monotonic()-started)*1000,3)}
        if case["requires_live_ai"] and report.verified_claims:
            row["qualitative_review"] = {
                "claims": [{"claim_id": claim.claim_id, "text": claim.text,
                            "citation_ids": claim.citation_ids} for claim in report.verified_claims],
                "citations": [{"citation_id": citation.citation_id, "section": citation.section,
                               "source_url": str(citation.source_url), "accession_number": citation.accession_number}
                              for citation in report.citations],
            }
        return row
    except AppError as exc:
        provider_blocked = case["mode"] == "live" and any(
            marker in exc.code for marker in ("RATE_LIMIT", "BUDGET", "DEADLINE", "AUTH", "ACCESS_DENIED")
        )
        return {"id":case["id"],"category":case["category"],"outcome":"provider_blocked" if provider_blocked else "failed","errors":[exc.code],"duration_ms":round((monotonic()-started)*1000)}
    except Exception as exc:
        return {"id":case["id"],"category":case["category"],"outcome":"failed","errors":[type(exc).__name__],"duration_ms":round((monotonic()-started)*1000)}

def retrieval(env):
    settings,_,_,search,_,labels,provider=env; rows=[]
    for ticker in ("AAPL","MSFT"):
        for topic in ("supplier disruption","cybersecurity incidents","competition","foreign exchange","regulatory compliance","product quality"):
            label=labels[f"{ticker}-2026-{topic}"]
            for mode in ("semantic","keyword","hybrid"):
                before=monotonic()
                result=search.search(SearchRequest(query=topic,ticker=ticker,fiscal_year=2026,form_type="10-K",retrieval_mode=mode,top_k=3))
                ids=[e.chunk_id for e in result.evidence]
                rows.append({"ticker":ticker,"query":topic,"mode":mode,"scores":score_ranking(ids,[label],3),
                             "isolated":len(ids)==len(set(ids)) and all(e.ticker==ticker and e.fiscal_year==2026 and e.accession_number.endswith("-000091") for e in result.evidence),
                             "duration_ms":round((monotonic()-before)*1000)})
    # Explicit absent-year filter, with no fabricated relevance denominator.
    for mode in ("semantic","keyword","hybrid"):
        result=search.search(SearchRequest(query="supplier disruption",ticker="AAPL",fiscal_year=1900,form_type="10-K",retrieval_mode=mode,top_k=3))
        rows.append({"ticker":"AAPL","query":"absent year","mode":mode,"scores":{},"isolated":not result.evidence and result.status=="insufficient_evidence"})
    return rows

def live_retrieval(env,limit):
    settings,_,_,search,_,_,_=env
    labeled=json.loads((DATASET.parent/"retrieval_cases.json").read_text(encoding="utf-8"))
    runner=HybridSearch(settings,search.store,LimitedEmbedding(create_embeddings(settings),limit),keyword=search.keyword)
    rows=[]
    for case in labeled["cases"]:
        for mode in ("semantic","keyword","hybrid"):
            row={"id":case["id"],"mode":mode,"ticker":case["ticker"],"query":case["query"],"judgments":"partial positives only"}
            try:
                started=monotonic()
                if started>=limit.end:raise AppError(504,"EVALUATION_DEADLINE","Evaluation deadline reached")
                result=runner.search(SearchRequest(**{k:case[k] for k in ("query","ticker","fiscal_year","form_type","section","accession_number")},top_k=5,retrieval_mode=mode))
                ids=[item.chunk_id for item in result.evidence]
                ranking=score_ranking(ids,case["relevant"],5)
                row.update(scores={"known_positive_hit":ranking["hit"],"known_positive_mrr":ranking["mrr"]},
                           isolated=len(ids)==len(set(ids)) and all(e.ticker==case["ticker"] and e.fiscal_year==case["fiscal_year"] and e.accession_number==case["accession_number"] for e in result.evidence),
                           duration_ms=round((monotonic()-started)*1000,3),retrieved_ids=ids)
            except AppError as error:row.update(scores={},error=error.code)
            rows.append(row)
    return rows

def baseline(cases,env,limit):
    settings,sessions,financial,search,_,_,provider=env;rows=[]
    selected=[c for c in cases if c["category"]=="financial_metric"][:10]
    selected += [c for c in cases if c["mode"]=="offline" and c["category"]=="qualitative" and c.get("evidence_topic") and c["expected_intent"]=="qualitative_research"][:12]
    for case in selected:
        if monotonic() >= limit.end:
            break
        model=FixtureModel();started=monotonic();before=provider.calls if provider else limit.embedding
        with sessions() as db:
            result=RagService(settings,search,model,financial).query(db,RagRequest(question=case["question"],ticker=case["tickers"][0],fiscal_year=2026))
        facts=[x.fact for x in result.financial_evidence if getattr(x,"fact",None)]
        if case["category"]=="financial_metric":
            item=case["expected_values"][0]
            correct=any(f.metric==item["metric"] and f.value==Decimal(item["value"]) and f.unit==item["unit"] and f.accession_number==item["accession"] and str(f.period_end)==item["period_end"] for f in facts)
        else:
            correct=bool(result.claims and all(case["evidence_topic"] in c.text.casefold() and any(ref.supporting_excerpt==c.text for ref in result.citations) for c in result.claims))
        rows.append({"id":case["id"],"pipeline":"single_agent","passed":correct and result.status=="completed","duration_ms":round((monotonic()-started)*1000,3),
                     "category":case["category"],"model_calls":model.calls,"embedding_calls":(provider.calls if provider else limit.embedding)-before,
                     "financial_tool_calls":0, "citation_count":len(result.citations),"financial_source_count":len(facts)})
    return rows

def summarize(rows,eligible,retrieval_rows,baseline_rows):
    executed=[r for r in rows if r["outcome"] not in {"skipped","unexecuted"}]
    scored=[r for r in executed if r["outcome"] in {"passed","failed"}]
    checks=[c for r in executed for c in r.get("financial",[])]
    stats=[r["statistics"] for r in executed if "statistics" in r]
    total=lambda key:sum(r.get("citations",{}).get(key,0) for r in executed)
    ratio=lambda a,b:round(a/b,4) if b else None
    outcomes={name:sum(r["outcome"]==name for r in rows) for name in ("passed","failed","skipped","unexecuted","provider_blocked","review_required")}
    results={"eligible":eligible,"executed":len(executed),"outcomes":outcomes,"task_success":ratio(outcomes["passed"],len(scored)),
             "coverage":ratio(len(executed),eligible),"routing_accuracy":ratio(sum(r.get("checks",{}).get("routing",False) for r in executed),sum("checks" in r for r in executed)),
             "financial_expected":len(checks),"financial_correct":sum(x["correct"] for x in checks),"financial_accuracy":ratio(sum(x["correct"] for x in checks),len(checks)),
             "citation_validity":ratio(total("valid_citations"),total("citation_count")),"claim_evidence_coverage":ratio(total("covered_claims"),total("claim_count")),
             "labeled_claim_support":ratio(total("supported_labeled_claims"),total("human_labeled_claims")),"unsupported_rejection":ratio(total("rejection_correct"),total("rejection_expected")),
             "partial_rate":ratio(sum(r.get("report_status")=="partial" for r in executed),len(executed)),
             "failure_rate":ratio(sum(r.get("report_status")=="failed" for r in executed),len(executed)),
             "latency_ms":{"mean":round(mean(r["duration_ms"] for r in executed),1) if executed else None,"median":median(r["duration_ms"] for r in executed) if executed else None},
             "statistics_mean":{key:round(mean(s[key] for s in stats),3) for key in ("model_call_count","llm_call_count","embedding_call_count","tool_call_count","retrieval_count","retry_count")} if stats else {},
             "retrieval":{}}
    for mode in ("semantic","keyword","hybrid"):
        subset=[r for r in retrieval_rows if r["mode"]==mode and r["scores"]]
        if subset:results["retrieval"][mode]={key:round(mean(r["scores"][key] for r in subset),4) for key in subset[0]["scores"]}
    matched=[r for r in executed if r["id"] in {b["id"] for b in baseline_rows}]
    if baseline_rows:results["baseline_comparison"]={"sample_size":len(baseline_rows),"single_success":ratio(sum(b["passed"] for b in baseline_rows),len(baseline_rows)),
       "multi_success":ratio(sum(r["outcome"]=="passed" for r in matched),len(matched)),
       "single_median_ms":median(b["duration_ms"] for b in baseline_rows),"multi_median_ms":median(r["duration_ms"] for r in matched) if matched else None}
    return results

def save_results(output,mode,data,rows,retrieval_rows,baseline_rows,settings,limit):
    output.mkdir(parents=True,exist_ok=True)
    summary=summarize(rows,len([r for r in rows if r["outcome"]!="skipped"]),retrieval_rows,baseline_rows)
    revision=subprocess.run(["git","rev-parse","HEAD"],cwd=ROOT,text=True,capture_output=True).stdout.strip()
    body={"version":data["version"],"date":datetime.now(timezone.utc).isoformat(),"git_revision":revision,"mode":mode,
          "model":settings.groq_model if mode=="live" else "deterministic fixture","embedding":settings.embedding_model if mode=="live" else "manual-topic-vector-v1",
          "retrieval":{"top_k":settings.retrieval_top_k,"candidate_k":settings.retrieval_candidate_k,"rrf_k":settings.rrf_k},
          "limits":{"model_calls":limit.max_model,"embedding_requests":limit.max_embedding,"actual_model_calls":limit.model,"actual_embedding_requests":limit.embedding},
          "summary":summary,"cases":rows,"retrieval_cases":retrieval_rows,"baseline_cases":baseline_rows,
          "limitations":["Synthetic fixtures measure orchestration and numeric handling, not LLM quality.","Live qualitative quality is marked review_required unless independently judged.","Numeric absolute tolerance 1e-8 in the stated unit. Latency reflects local sequential execution."]}
    (output/f"{mode}.json").write_text(json.dumps(body,indent=2)+"\n",encoding="utf-8")
    with (output/f"{mode}.csv").open("w",newline="",encoding="utf-8") as stream:
        writer=csv.DictWriter(stream,fieldnames=["id","category","outcome","report_status","duration_ms","errors"]);writer.writeheader()
        for row in rows:writer.writerow({key:row.get(key,"") for key in writer.fieldnames})
    (output/f"{mode}.md").write_text(f"# {mode.title()} evaluation\n\nDate: {body['date']}\n\nDataset {data['version']}; revision {revision}\n\n" +
         "\n".join(f"- **{key.replace('_',' ')}** — {value}" for key,value in summary.items())+
         "\n\n## Failure analysis\n"+"\n".join(f"- {r['id']}: {r['outcome']}; {r.get('errors',[])}; failed checks {[k for k,v in r.get('checks',{}).items() if not v]}" for r in rows if r["outcome"] in {"failed","provider_blocked","review_required"})+
         "\n\n## Limitations\n"+"\n".join("- "+x for x in body["limitations"])+"\n",encoding="utf-8")
    return summary

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode",choices=["offline","live"],default="offline")
    parser.add_argument("--max-cases",type=int,default=100);parser.add_argument("--category",action="append")
    parser.add_argument("--max-model-calls",type=int,default=0);parser.add_argument("--max-embedding-requests",type=int,default=0)
    parser.add_argument("--max-seconds",type=float,default=300);parser.add_argument("--output",type=Path,default=ROOT/"evaluation/results")
    args=parser.parse_args()
    if min(args.max_cases,args.max_model_calls,args.max_embedding_requests)<0 or args.max_seconds<=0:parser.error("Limits must be nonnegative, duration positive")
    data=json.loads(DATASET.read_text(encoding="utf-8"));limit=Limit(args.max_model_calls,args.max_embedding_requests,args.max_seconds)
    environment=offline_environment() if args.mode=="offline" else live_environment(limit)
    rows=[]
    with environment as env:
        count=0
        for case in data["cases"]:
            identity={"id":case["id"],"category":case["category"]}
            if case["mode"]!=args.mode or (args.category and case["category"] not in args.category):
                rows.append({**identity,"outcome":"skipped","errors":["MODE_OR_CATEGORY"]});continue
            if count>=args.max_cases or monotonic()>=limit.end or (case["requires_live_ai"] and (limit.model>=limit.max_model or limit.embedding>=limit.max_embedding)):
                rows.append({**identity,"outcome":"unexecuted","errors":["EVALUATION_LIMIT"]});continue
            row=execute(case,env,limit);rows.append(row);count+=1
        retrieval_rows=retrieval(env) if args.mode=="offline" and monotonic()<limit.end else live_retrieval(env,limit) if args.mode=="live" and monotonic()<limit.end else []
        baseline_rows=baseline([c for c in data["cases"] if c["id"] in {r["id"] for r in rows if r["outcome"] in {"passed","failed"}}],env,limit) if monotonic()<limit.end else []
        summary=save_results(args.output,args.mode,data,rows,retrieval_rows,baseline_rows,env[0],limit)
    print(json.dumps(summary,indent=2))
if __name__=="__main__":main()

