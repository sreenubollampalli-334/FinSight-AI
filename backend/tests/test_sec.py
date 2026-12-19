from datetime import date

import httpx
import pytest

from app.config import Settings
from app.core.exceptions import AppError
from app.models.enums import FormType
from app.services import sec
from app.services.companies import canonical_ticker, normalize_cik, supported_company
from app.services.storage import LocalStorage


@pytest.fixture
def client_factory(tmp_path, monkeypatch):
    monkeypatch.setattr(sec, "_throttle", lambda rate: None)
    monkeypatch.setattr(sec, "sleep", lambda seconds: None)
    def make(handler, **kwargs):
        settings = Settings(_env_file=None, sec_user_agent="FinSight Test test@example.test", **kwargs)
        return sec.SecClient(settings, LocalStorage(tmp_path), httpx.MockTransport(handler))
    return make


SUBMISSIONS = {
    "cik": "0000320193", "filings": {"recent": {
        "form": ["10-Q", "10-K", "10-K"],
        "accessionNumber": ["0000320193-26-000002", "0000320193-25-000001", "0000320193-24-000001"],
        "filingDate": ["2026-01-30", "2025-10-31", "2024-11-01"],
        "reportDate": ["2025-12-31", "2025-09-27", "2024-09-28"],
        "primaryDocument": ["quarter.htm", "annual.htm", "prior.htm"],
    }},
}


def test_company_identifiers():
    assert normalize_cik(320193) == "0000320193"
    assert normalize_cik("0000320193") == "0000320193"
    assert canonical_ticker(" goog ") == "GOOGL"
    assert supported_company("GOOG").cik == "0001652044"
    assert supported_company("320193").ticker == "AAPL"
    with pytest.raises(ValueError):
        normalize_cik("../123")
    with pytest.raises(AppError):
        supported_company("UNKNOWN")


def test_discovery_and_metadata(client_factory):
    client = client_factory(lambda request: httpx.Response(200, json=SUBMISSIONS))
    annual = client.discover("320193", limit=1)[0]
    assert annual.filing_date == date(2025, 10, 31)
    assert annual.period_end == date(2025, 9, 27)
    assert annual.fiscal_year is None
    assert annual.source_url.endswith("/320193/000032019325000001/annual.htm")
    assert client.discover("320193", FormType.TEN_Q)[0].form_type == FormType.TEN_Q
    assert client.discover("320193", accession="0000320193-24-000001")[0].primary_document == "prior.htm"


def test_mapping_and_cache(client_factory):
    calls = []
    def handler(request):
        calls.append(request)
        return httpx.Response(200, json={"0": {"ticker": "AAPL", "cik_str": 320193}})
    client = client_factory(handler)
    assert client.ticker_mapping() == {"AAPL": "0000320193"}
    assert client.ticker_mapping() == {"AAPL": "0000320193"}
    assert len(calls) == 1


def test_company_facts_snapshot(client_factory):
    client = client_factory(lambda request: httpx.Response(200, json={"cik": 320193, "facts": {}}))
    assert client.company_facts("320193")["facts"] == {}
    assert len(list(client.storage.root.glob("facts/0000320193/*.json"))) == 1


@pytest.mark.parametrize("url", [
    "https://evil.example/x", "http://www.sec.gov/files/company_tickers.json",
    "https://www.sec.gov.evil.example/files/company_tickers.json",
    "https://www.sec.gov@evil.example/files/company_tickers.json",
    "https://www.sec.gov/Archives/edgar/data/1/../../anything",
])
def test_domain_allowlist(url):
    with pytest.raises(AppError):
        sec.validate_sec_url(url)


def test_403_never_retried(client_factory):
    calls = []
    def handler(request):
        calls.append(request)
        return httpx.Response(403)
    client = client_factory(handler)
    with pytest.raises(AppError) as error:
        client.ticker_mapping()
    assert error.value.code == "SEC_ACCESS_DENIED"
    assert len(calls) == 1


def test_retry_after_and_temporary_failure(client_factory, monkeypatch):
    delays = []
    monkeypatch.setattr(sec, "sleep", delays.append)
    responses = iter([httpx.Response(429, headers={"Retry-After": "3"}), httpx.Response(200, json={})])
    client = client_factory(lambda request: next(responses))
    assert client.ticker_mapping() == {}
    assert delays == [3]


def test_timeout_is_bounded(client_factory):
    calls = []
    def handler(request):
        calls.append(request)
        raise httpx.ReadTimeout("mock")
    client = client_factory(handler, sec_retry_limit=1)
    with pytest.raises(AppError) as error:
        client.ticker_mapping()
    assert error.value.code == "SEC_TIMEOUT"
    assert len(calls) == 2


def test_response_size_limit(client_factory):
    client = client_factory(lambda request: httpx.Response(200, content=b"x" * 2000), sec_max_response_bytes=1024)
    with pytest.raises(AppError) as error:
        client.ticker_mapping()
    assert error.value.code == "SEC_RESPONSE_TOO_LARGE"


def test_invalid_submission_payload(client_factory):
    client = client_factory(lambda request: httpx.Response(200, json={"cik": 320193, "filings": {}}))
    with pytest.raises(AppError) as error:
        client.discover("320193")
    assert error.value.code == "SEC_INVALID_RESPONSE"
