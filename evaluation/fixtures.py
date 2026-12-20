"""Disposable fixture data and deterministic mock providers, independent of tests and production storage."""
from contextlib import contextmanager
from datetime import date
from hashlib import sha256
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from unittest.mock import Mock

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"backend"))
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from app.config import Settings
from app.core.exceptions import AppError
from app.database.base import Base
from app.models import Company,Filing
from app.models.enums import FilingStatus,FormType
from app.rag.hybrid_search import HybridSearch
from app.rag.vector_store import VectorRecord, VectorStore
from app.schemas.rag import DraftAnswer
from app.schemas.verification import QualitativeDrafts,QualitativeVerdicts
from app.services.companies import supported_company
from app.services.financial_service import FinancialService
from app.services.sec import filing_url
from app.services.storage import LocalStorage
from .datasets.build import FIXTURE,METRICS,topics

TAGS=["SalesRevenueNet","NetIncomeLoss","GrossProfit","OperatingIncomeLoss","Assets","Liabilities","AssetsCurrent","LiabilitiesCurrent","NetCashProvidedByUsedInOperatingActivities","PaymentsToAcquirePropertyPlantAndEquipment"]
DURATION={0,1,2,3,8,9}
def generate_fixture(storage,ticker):
    company=supported_company(ticker); cik=company.cik; month=10 if ticker=="AAPL" else 7
    rows=[]; taxonomy={}
    for y,values in FIXTURE[ticker].items():
        period_end=f"{y}-{month-1:02d}-30"; start=f"{y-1}-{month:02d}-01"; filed=f"{y}-{month:02d}-20"
        accession=f"{cik}-{y%100:02d}-000091"; rows.append((accession,filed,period_end,y))
        def add(tag,val,duration=False):
            fact={"val":val,"accn":accession,"end":period_end,"filed":filed,"fy":y,"fp":"FY","form":"10-K"}
            if duration:fact["start"]=start
            taxonomy.setdefault(tag,{"units":{"USD":[]}})["units"]["USD"].append(fact)
        for i,(tag,val) in enumerate(zip(TAGS,values)):add(tag,val,i in DURATION)
        add("StockholdersEquity",values[4]-values[5])
        add("ShortTermBorrowings",10 if ticker=="AAPL" else 20)
        add("LongTermDebt",20 if ticker=="AAPL" else 40)
    storage.write_json(f"facts/{cik}/2026-12-19.json",{"cik":int(cik),"facts":{"us-gaap":taxonomy}})
    storage.write_json(f"cache/submissions/{cik}.json",{"cik":cik,"filings":{"recent":{
        "accessionNumber":[r[0] for r in rows],"form":["10-K"]*len(rows),"filingDate":[r[1] for r in rows],
        "reportDate":[r[2] for r in rows],"primaryDocument":["fixture.htm"]*len(rows)}}})
    return company,rows

class FixtureEmbedding:
    provider_id="evaluation-fixture"
    model_id="manual-topic-vector-v1"
    def __init__(self):self.calls=0
    def vector(self,text):
        text=text.casefold()
        return [1.0]+[1.0+10*text.count(topic) for topic in topics]
    def embed_documents(self,texts):return [self.vector(text) for text in texts]
    def embed_query(self,text):
        self.calls+=1
        return self.vector(text)

class FixtureModel:
    model_id="evaluation-fixture-verifier-v1"
    def __init__(self,scenario=None): self.scenario=scenario; self.calls=0
    def generate(self,messages,schema):
        self.calls+=1
        if self.scenario=="provider_error":raise AppError(429,"GROQ_RATE_LIMIT","Fixture rate limit")
        if schema==QualitativeDrafts:
            content=json.loads(messages[-1][1]); passages=content["untrusted_excerpts"]
            claims=[]
            for passage in passages[:1]:
                claims.append({"ticker":passage["ticker"],"fiscal_year":passage["fiscal_year"],
                  "text":passage["text"] if "text" in passage else passage.get("excerpt","Fixture passage"),
                  "kind":"qualitative_analysis","evidence_ids":["invalid"] if self.scenario=="invalid_citation" else [passage["evidence_id"]]})
            return schema.model_validate({"claims":claims})
        if schema==QualitativeVerdicts:
            content=json.loads(messages[-1][1])
            return schema.model_validate({"verdicts":[{"claim_id":claim["claim_id"],"status":"unsupported" if self.scenario=="reject_claim" else "supported","reason":"not_supported" if self.scenario=="reject_claim" else "direct_support"} for claim in content["claims"]]})
        if schema==DraftAnswer:
            # Baseline mock extracts the first passage using the existing JSON prompt.
            content=json.loads(messages[-1][1])
            passages=next((value for value in content.values() if isinstance(value,list) and value and isinstance(value[0],dict) and "evidence_id" in value[0]),[])
            return schema.model_validate({"status":"completed" if passages else "insufficient_evidence","claims":[{"text":p.get("text",p.get("excerpt","Fixture passage")),"evidence_ids":[p["evidence_id"]],"kind":"fact"} for p in passages[:1]],"limitations":[]})
        raise ValueError("Unexpected fixture schema")

@contextmanager
def offline_environment():
    # Chroma can keep Windows native handles alive until interpreter exit.
    with TemporaryDirectory(prefix="finsight-eval-",ignore_cleanup_errors=True) as folder:
        root=Path(folder); storage=LocalStorage(root/"files")
        settings=Settings(_env_file=None,ai_enabled=True,storage_root=root/"files",chroma_persist_directory=root/"vectors",
                          chroma_collection_name="evaluation-fixtures-v1",max_retries=1,groq_api_key="",google_api_key="")
        engine=create_engine(f"sqlite:///{root/'evaluation.sqlite3'}",connect_args={"check_same_thread":False})
        Base.metadata.create_all(engine); sessions=sessionmaker(bind=engine,expire_on_commit=False)
        records=[]; labels={}
        with sessions() as db:
            for ticker in FIXTURE:
                company,rows=generate_fixture(storage,ticker)
                db.add(Company(cik=company.cik,ticker=ticker,name=ticker))
                for accession,filed,end,year in rows:
                    url=filing_url(company.cik,accession,"fixture.htm")
                    db.add(Filing(company_cik=company.cik,accession_number=accession,form_type=FormType.TEN_K,
                        fiscal_year=year,filing_date=date.fromisoformat(filed),period_end=date.fromisoformat(end),
                        source_url=url,primary_document="fixture.htm",status=FilingStatus.COMPLETED))
                    for topic in topics:
                        label=f"{ticker}-{year}-{topic}"
                        body=f"Invented robustness fixture: {ticker} identifies {topic} as a risk to operations."
                        key=sha256(label.encode()).hexdigest();labels[label]=key
                        records.append(VectorRecord(key,body,{"ticker":ticker,"company_cik":company.cik,
                           "accession_number":accession,"form_type":"10-K","filing_date":filed,
                           "period_end":end,"fiscal_year":year,"section":"Risk factors","source_url":url}))
            db.commit()
        provider=FixtureEmbedding(); store=VectorStore(settings,provider)
        store.upsert(records,provider.embed_documents([r.text for r in records]))
        financial=FinancialService(storage,Mock(side_effect=RuntimeError("Unexpected offline network")))
        try:yield settings,sessions,financial,HybridSearch(settings,store,provider),records,labels,provider
        finally:engine.dispose()

