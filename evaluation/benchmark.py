"""Measure production keyword retrieval cache reuse on an isolated controlled corpus."""
from time import perf_counter
from statistics import median
import json
from .fixtures import ROOT,offline_environment
from app.rag.hybrid_search import HybridSearch
from app.schemas.rag import SearchRequest

def main():
    with offline_environment() as env:
        settings,_,_,search,_,_,provider=env
        request=SearchRequest(query="supplier disruption",ticker="AAPL",fiscal_year=2026,form_type="10-K",retrieval_mode="keyword",top_k=3)
        repetitions=20;cold=[];shared=[]
        expected=[r.chunk_id for r in search.search(request).evidence]
        for i in range(repetitions):
            started=perf_counter()
            a=HybridSearch(settings,search.store,provider).search(request)
            cold.append((perf_counter()-started)*1000)
            started=perf_counter()
            b=HybridSearch(settings,search.store,provider,keyword=search.keyword).search(request)
            shared.append((perf_counter()-started)*1000)
            assert [r.chunk_id for r in a.evidence]==[r.chunk_id for r in b.evidence]==expected
        result={"corpus_records":len(search.store.records()),"repetitions":repetitions,"cold_median_ms":round(median(cold),3),
                "shared_median_ms":round(median(shared),3),"ranking_identical":True,"measurement_scope":"isolated synthetic corpus, sequential keyword queries"}
    (ROOT/"evaluation/results/cache-benchmark.json").write_text(json.dumps(result,indent=2)+"\n",encoding="utf-8")
    print(json.dumps(result,indent=2))
if __name__=="__main__":main()

