import hashlib
import json


def stable_id(prefix: str, *values) -> str:
    payload = json.dumps(values, sort_keys=True, default=str, ensure_ascii=False, separators=(",", ":"))
    return prefix + hashlib.sha256(payload.encode()).hexdigest()[:24]


def merge_by(key):
    def merge(left, right):
        merged = {key(item): item for item in left or []}
        merged.update({key(item): item for item in right or []})
        return list(merged.values())
    return merge


def unique_strings(left: list[str], right: list[str]) -> list[str]:
    return list(dict.fromkeys((left or []) + (right or [])))


merge_evidence = merge_by(lambda item: item.chunk_id)
merge_tool_results = merge_by(lambda item: item.result_id)
merge_queries = merge_by(lambda item: item.query_id)
merge_verifications = merge_by(lambda item: item.claim_id)
merge_facts = merge_by(lambda item: (item.ticker, item.metric, item.fiscal_year, item.period_end, item.accession_number))
merge_calculations = merge_by(lambda item: (item.ticker, item.metric, item.reporting_period.fiscal_year if item.reporting_period else None))
