from collections import OrderedDict
import re
from threading import RLock

from rank_bm25 import BM25Okapi

from app.rag.vector_store import VectorRecord, VectorStore

TOKEN_PATTERN = re.compile(r"10-[kq]|\d+(?:,\d{3})*(?:\.\d+)?%?|[a-z][a-z0-9]*", re.IGNORECASE)


def tokenize(text: str) -> list[str]:
    return [token.casefold().replace(",", "") for token in TOKEN_PATTERN.findall(text)]


class KeywordSearch:
    def __init__(self, store: VectorStore):
        self.store = store
        self._version = None
        self._records: list[VectorRecord] = []
        self._tokens: dict[str, list[str]] = {}
        self._filtered = OrderedDict()
        self._lock = RLock()

    def _refresh(self) -> None:
        version = self.store.revision()
        if version != self._version:
            self._records = sorted(self.store.records(), key=lambda record: record.chunk_id)
            self._tokens = {
                record.chunk_id: tokenize(record.text + " " + record.metadata["ticker"] + " " + record.metadata["section"])
                for record in self._records
            }
            self._filtered.clear()
            self._version = version

    def matching(self, filters: dict) -> list[VectorRecord]:
        with self._lock:
            self._refresh()
            return [
                record for record in self._records if all(record.metadata.get(key) == value for key, value in filters.items())
            ]

    def search(self, query: str, filters: dict, limit: int) -> list[tuple[VectorRecord, float]]:
        with self._lock:
            records = self.matching(filters)
            if not records:
                return []
            key = tuple(sorted(filters.items()))
            if key not in self._filtered:
                corpus = [self._tokens[record.chunk_id] for record in records]
                self._filtered[key] = (records, BM25Okapi(corpus))
                if len(self._filtered) > 16:
                    self._filtered.popitem(last=False)
            self._filtered.move_to_end(key)
            records, index = self._filtered[key]
            terms = tokenize(query)
            if not terms:
                return []
            scores = index.get_scores(terms)
            matches = [
                (record, float(score)) for record, score in zip(records, scores)
                if set(terms).intersection(self._tokens[record.chunk_id])
            ]
            return sorted(matches, key=lambda item: (-item[1], item[0].chunk_id))[:limit]
