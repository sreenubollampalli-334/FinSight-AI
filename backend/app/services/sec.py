from dataclasses import dataclass
from datetime import date, datetime, timezone
from email.utils import parsedate_to_datetime
import json
import re
from threading import Lock
from time import monotonic, sleep, time
from urllib.parse import urlsplit

import httpx

from app.config import Settings
from app.core.exceptions import AppError
from app.core.execution_deadline import check_deadline
from app.models.enums import FormType
from app.services.companies import normalize_cik
from app.services.storage import LocalStorage

SEC_MAPPING = "https://www.sec.gov/files/company_tickers.json"
SEC_SUBMISSIONS = "https://data.sec.gov/submissions/"
SEC_FACTS = "https://data.sec.gov/api/xbrl/companyfacts/"
SEC_ARCHIVES = "https://www.sec.gov/Archives/edgar/data/"
ACCESSION_PATTERN = r"[0-9]{10}-[0-9]{2}-[0-9]{6}"
DOCUMENT_PATTERN = r"[a-zA-Z0-9][a-zA-Z0-9_.-]{0,254}"
_rate_lock = Lock()
_next_request = 0.0


@dataclass(frozen=True)
class FilingMetadata:
    company_cik: str
    accession_number: str
    form_type: FormType
    filing_date: date
    period_end: date | None
    primary_document: str
    source_url: str
    fiscal_year: int | None = None


def filing_url(cik: str, accession: str, document: str) -> str:
    if not re.fullmatch(ACCESSION_PATTERN, accession) or not re.fullmatch(DOCUMENT_PATTERN, document):
        raise AppError(502, "SEC_INVALID_RESPONSE", "Invalid SEC filing identifier")
    return f"{SEC_ARCHIVES}{int(normalize_cik(cik))}/{accession.replace('-', '')}/{document}"


def validate_sec_url(url: str) -> None:
    parts = urlsplit(url)
    if (
        parts.scheme != "https" or parts.netloc not in {"www.sec.gov", "data.sec.gov"}
        or parts.fragment or parts.query
    ):
        raise AppError(400, "SEC_INVALID_URL", "Only approved SEC endpoints are allowed")
    if not (
        url == SEC_MAPPING
        or re.fullmatch(re.escape(SEC_SUBMISSIONS) + r"CIK[0-9]{10}\.json", url)
        or re.fullmatch(re.escape(SEC_FACTS) + r"CIK[0-9]{10}\.json", url)
        or re.fullmatch(re.escape(SEC_ARCHIVES) + r"[0-9]{1,10}/[0-9]{18}/" + DOCUMENT_PATTERN, url)
    ):
        raise AppError(400, "SEC_INVALID_URL", "Only approved SEC endpoints are allowed")


def _throttle(rate: float) -> None:
    global _next_request
    with _rate_lock:
        delay = _next_request - monotonic()
        if delay > 0:
            sleep(delay)
        _next_request = monotonic() + 1 / rate


def _retry_after(value: str | None) -> float:
    if not value:
        return 0
    try:
        return max(0, float(value))
    except ValueError:
        try:
            return max(0, parsedate_to_datetime(value).timestamp() - time())
        except (ValueError, TypeError, OverflowError):
            return 0


class SecClient:
    def __init__(self, settings: Settings, storage: LocalStorage, transport=None):
        self.settings = settings
        self.storage = storage
        self.transport = transport

    def _request(self, url: str) -> bytes:
        validate_sec_url(url)
        user_agent = self.settings.sec_user_agent.strip()
        if not re.search(r"[^\s@]+@[^\s@]+\.[^\s@]+", user_agent) or "\n" in user_agent or "\r" in user_agent:
            raise AppError(503, "SEC_USER_AGENT_REQUIRED", "Configure SEC_USER_AGENT with an application name and contact email")
        remaining = check_deadline()
        timeout = min(self.settings.sec_timeout_seconds, remaining) if remaining is not None else self.settings.sec_timeout_seconds
        with httpx.Client(
            timeout=timeout, follow_redirects=False,
            headers={"User-Agent": user_agent, "Accept": "*/*"}, transport=self.transport,
        ) as client:
            for attempt in range(self.settings.sec_retry_limit + 1):
                retry_after = 0.0
                _throttle(self.settings.sec_requests_per_second)
                check_deadline()
                try:
                    with client.stream("GET", url) as response:
                        status = response.status_code
                        if status == 200:
                            body = bytearray()
                            for block in response.iter_bytes(chunk_size=65536):
                                body.extend(block)
                                if len(body) > self.settings.sec_max_response_bytes:
                                    raise AppError(502, "SEC_RESPONSE_TOO_LARGE", "SEC response exceeded configured size limit")
                            return bytes(body)
                        if status == 403:
                            raise AppError(503, "SEC_ACCESS_DENIED", "SEC denied the request")
                        if status == 404:
                            raise AppError(404, "SEC_NOT_FOUND", "SEC resource was not found")
                        if status not in {429, 500, 502, 503, 504}:
                            raise AppError(502, "SEC_HTTP_ERROR", "Unexpected SEC response")
                        retry_after = _retry_after(response.headers.get("Retry-After"))
                        error = AppError(503, "SEC_RATE_LIMITED" if status == 429 else "SEC_UNAVAILABLE", "SEC temporarily unavailable")
                except httpx.TimeoutException:
                    error = AppError(504, "SEC_TIMEOUT", "SEC request timed out")
                except httpx.TransportError:
                    error = AppError(503, "SEC_CONNECTION_FAILED", "Unable to connect to SEC")
                if attempt == self.settings.sec_retry_limit or retry_after > 30:
                    raise error
                sleep(max(2 ** attempt, retry_after))
        raise RuntimeError("SEC retry loop exhausted")

    def _json(self, url: str, cache_path: str, ttl: int | None = None) -> dict:
        validate_sec_url(url)
        cache = self.storage.resolve(cache_path)
        lifetime = self.settings.sec_cache_seconds if ttl is None else ttl
        if lifetime and cache.is_file() and time() - cache.stat().st_mtime < lifetime:
            try:
                data = self.storage.read_json(cache_path)
                if isinstance(data, dict):
                    return data
            except (ValueError, OSError):
                pass
        try:
            payload = self._request(url)
            data = json.loads(payload)
        except (ValueError, UnicodeError):
            raise AppError(502, "SEC_INVALID_RESPONSE", "SEC response was not valid JSON") from None
        if not isinstance(data, dict):
            raise AppError(502, "SEC_INVALID_RESPONSE", "Unexpected SEC JSON structure")
        # Keep the original JSON numeric representation for later Decimal-based XBRL calculations.
        self.storage.write_bytes(cache_path, payload)
        return data

    def ticker_mapping(self) -> dict[str, str]:
        records = self._json(SEC_MAPPING, "cache/company_tickers.json")
        try:
            return {str(row["ticker"]).upper(): normalize_cik(row["cik_str"]) for row in records.values()}
        except (KeyError, TypeError, ValueError):
            raise AppError(502, "SEC_INVALID_RESPONSE", "Invalid SEC ticker mapping") from None

    def submissions(self, cik: str) -> dict:
        cik = normalize_cik(cik)
        data = self._json(f"{SEC_SUBMISSIONS}CIK{cik}.json", f"cache/submissions/{cik}.json")
        try:
            if normalize_cik(data["cik"]) != cik:
                raise ValueError
        except (KeyError, TypeError, ValueError):
            raise AppError(502, "SEC_INVALID_RESPONSE", "SEC submission company mismatch") from None
        return data

    def company_facts(self, cik: str) -> dict:
        cik = normalize_cik(cik)
        snapshot = datetime.now(timezone.utc).date().isoformat()
        data = self._json(f"{SEC_FACTS}CIK{cik}.json", f"facts/{cik}/{snapshot}.json", ttl=86400)
        try:
            if normalize_cik(data["cik"]) != cik or not isinstance(data["facts"], dict):
                raise ValueError
        except (KeyError, TypeError, ValueError):
            raise AppError(502, "SEC_INVALID_RESPONSE", "Invalid SEC company facts") from None
        return data

    def discover(self, cik: str, form: FormType = FormType.TEN_K, limit: int = 2, accession: str | None = None) -> list[FilingMetadata]:
        cik = normalize_cik(cik)
        if not 1 <= limit <= 20:
            raise AppError(422, "INVALID_LIMIT", "Filing limit must be between 1 and 20")
        try:
            recent = self.submissions(cik)["filings"]["recent"]
            fields = ("form", "accessionNumber", "filingDate", "reportDate", "primaryDocument")
            columns = [recent[field] for field in fields]
            if not all(isinstance(col, list) for col in columns) or len({len(col) for col in columns}) != 1:
                raise ValueError
            filings = []
            for filing_form, number, filed, report, document in zip(*columns):
                if filing_form != form.value or (accession and number != accession):
                    continue
                filings.append(FilingMetadata(
                    cik, number, form, date.fromisoformat(filed),
                    date.fromisoformat(report) if report else None, document,
                    filing_url(cik, number, document),
                ))
            return sorted(filings, key=lambda item: item.filing_date, reverse=True)[:limit]
        except (KeyError, TypeError, ValueError):
            raise AppError(502, "SEC_INVALID_RESPONSE", "Invalid SEC filing submissions") from None

    def download_filing(self, filing: FilingMetadata) -> bytes:
        return self._request(filing_url(filing.company_cik, filing.accession_number, filing.primary_document))
