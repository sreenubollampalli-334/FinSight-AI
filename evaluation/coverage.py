"""Inspect the actual local database, cached financial coverage and Chroma metadata without mutating application data."""
from pathlib import Path
from datetime import date,datetime,timezone
import json,sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"backend"))
from sqlalchemy import inspect,select,text
from app.config import get_settings
from app.database.session import SessionLocal,engine
from app.models import Company,Filing
from app.models.enums import FilingStatus
from app.services.companies import SUPPORTED_COMPANIES
from app.services.financial_service import get_financial_service
from app.financial.metrics import FinancialMetric
from app.rag.dependencies import get_ai_service
from app.services.ingestion import IngestionService

def main():
    settings=get_settings()
    ai=get_ai_service()
    records=ai.store.records()
    index=ai.store.status().model_dump(mode="json")
    sources=[]
    with SessionLocal() as db:
        migration=db.execute(text("SELECT version_num FROM alembic_version")).scalar_one()
        for company in SUPPORTED_COMPANIES:
            cached=sorted((settings.storage_root/"facts"/company.cik).glob("*.json"))
            cutoff=date.fromisoformat(cached[-1].stem) if cached else None
            filings=db.scalars(select(Filing).where(Filing.company_cik==company.cik)).all()
            row={"ticker":company.ticker,"supported":db.get(Company,company.cik) is not None,"snapshot_date":str(cutoff) if cutoff else None,
                 "ingested_filings":[{"accession":f.accession_number,"year":f.fiscal_year,"status":f.status.value} for f in filings],
                 "indexed_chunks":sum(r.metadata["ticker"]==company.ticker for r in records),"financial_years":[]}
            cache_path=settings.storage_root/"cache"/"submissions"/(company.cik+".json")
            if cache_path.exists():
                submissions=json.loads(cache_path.read_text(encoding="utf-8"))
                recent=submissions.get("filings",{}).get("recent",{})
                row["cached_annual_filings"]=sum(form=="10-K" for form in recent.get("form",[]))
                row["cached_quarterly_filings"]=sum(form=="10-Q" for form in recent.get("form",[]))
            if cutoff:
                for year in (2025,2026):
                    try:
                        response=get_financial_service().metrics(company.ticker,year,[FinancialMetric.REVENUE,FinancialMetric.NET_INCOME,FinancialMetric.TOTAL_ASSETS],as_of=cutoff,db=db)
                        row["financial_years"].append({"year":year,"metrics":{m.metric:m.status for m in response.metrics}})
                    except Exception as error:row["financial_years"].append({"year":year,"error":getattr(error,"code",type(error).__name__)})
            sources.append(row)
    schema=inspect(engine)
    database={"migration":migration,"foreign_keys":sum(len(schema.get_foreign_keys(table)) for table in schema.get_table_names()),
              "research_events_unique":[c.get("column_names") for c in schema.get_unique_constraints("research_events")],
              "saved_reports_unique":[c.get("column_names") for c in schema.get_unique_constraints("saved_reports")],
              "feedback_indexes":[i.get("column_names") for i in schema.get_indexes("feedback")],
              "refresh_token_unique":[c.get("column_names") for c in schema.get_unique_constraints("refresh_tokens")]}
    result={"timestamp":datetime.now(timezone.utc).isoformat(),"company_coverage":sources,"index":index,
            "unique_vector_ids":len({r.chunk_id for r in records})==len(records),
            "metadata_valid":all(r.metadata.get("ticker") and r.metadata.get("fiscal_year") and r.metadata.get("accession_number") for r in records),
            "database":database}
    (ROOT/"evaluation/results/coverage.json").write_text(json.dumps(result,indent=2,default=str)+"\n",encoding="utf-8")
    print(json.dumps(result,indent=2,default=str))
if __name__=="__main__":main()

