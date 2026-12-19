from datetime import date
from pathlib import Path
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.config import Settings, get_settings
from app.core.exceptions import AppError
from app.database.base import Base
from app.database.session import get_db
from app.main import app
from app.auth.dependencies import current_user
from app.models import User
from app.models.enums import UserRole
from app.models import Company, Filing, IngestionJob
from app.models.enums import FormType, FilingStatus, IngestionStatus
from app.services.chunking import create_chunks, TOKEN
from app.services.companies import get_company, seed_companies
from app.services.dependencies import get_ingestion_service
from app.services.document_parser import parse_filing
from app.services.ingestion import IngestionService
from app.services.sec import FilingMetadata, filing_url
from app.services.storage import LocalStorage, sha256

HTML = (Path(__file__).parent / "fixtures" / "annual_filing.html").read_bytes()
CIK = "0000320193"
ACCESSION = "0000320193-25-000001"
METADATA = FilingMetadata(CIK, ACCESSION, FormType.TEN_K, date(2025, 10, 31),
                          date(2025, 9, 27), "annual.htm", filing_url(CIK, ACCESSION, "annual.htm"))


@pytest.fixture
def pipeline(tmp_path):
    engine = create_engine("sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    settings = Settings(_env_file=None, storage_root=tmp_path, app_env="development", ingestion_enabled=True)
    storage = LocalStorage(tmp_path)
    sec = Mock()
    sec.discover.return_value = [METADATA]
    sec.download_filing.return_value = HTML
    service = IngestionService(settings, storage, sec, factory)
    with factory() as db:
        assert seed_companies(db) == 5
        assert seed_companies(db) == 0
    yield service, factory
    engine.dispose()


def test_storage_paths_and_atomic_writes(tmp_path):
    storage = LocalStorage(tmp_path)
    for path in ("../outside", "/absolute", "C:/bad", "raw\\..\\bad"):
        with pytest.raises(ValueError):
            storage.resolve(path)
    relative = storage.write_bytes("raw/example.html", b"content")
    original = storage.resolve(relative).stat().st_mtime_ns
    storage.write_bytes(relative, b"content")
    assert storage.resolve(relative).stat().st_mtime_ns == original
    assert storage.read_bytes(relative) == b"content"
    assert len(sha256(b"content")) == 64


def test_parser_preserves_financial_content():
    parsed = parse_filing(HTML)
    assert parsed.fiscal_year == 2025
    sections = {block.section for block in parsed.blocks}
    assert {"Business overview", "Risk factors", "Management discussion and analysis", "Financial statements"} <= sections
    table = next(block.text for block in parsed.blocks if block.kind == "table")
    assert "Illustrative statement (in millions)" in table
    assert "Net sales | 123 | 100" in table
    combined = " ".join(block.text for block in parsed.blocks)
    assert "Hidden fixture value" not in combined
    assert "secret_fixture_script" not in combined
    assert parse_filing(b"<p>Unknown fiscal year</p>").fiscal_year is None


def test_chunk_ids_metadata_and_bounds():
    document = parse_filing(HTML)
    chunks = create_chunks(document, METADATA, "AAPL", size=25, overlap=5)
    assert chunks == create_chunks(document, METADATA, "AAPL", size=25, overlap=5)
    assert len({chunk["chunk_id"] for chunk in chunks}) == len(chunks)
    assert all(chunk["fiscal_year"] == 2025 and chunk["source_url"] == METADATA.source_url for chunk in chunks)
    assert all(chunk["content_hash"] == sha256(chunk["text"].encode("utf-8")) for chunk in chunks)
    assert all(len(TOKEN.findall(chunk["text"])) <= 25 for chunk in chunks)
    assert any("Net sales" in chunk["text"] for chunk in chunks)


def test_ingestion_end_to_end_and_duplicate_prevention(pipeline):
    service, factory = pipeline
    with factory() as db:
        assert get_company(db, "GOOG").ticker == "GOOGL"
        assert db.scalar(select(func.count()).select_from(Company)) == 5
        job = service.queue(db, get_company(db, "AAPL"), METADATA)
        duplicate = service.queue(db, get_company(db, "AAPL"), METADATA)
        assert job.id == duplicate.id and job.status == IngestionStatus.QUEUED
        job_id = job.id
    service.run(job_id)
    service.run(job_id)
    with factory() as db:
        job = db.get(IngestionJob, job_id)
        assert job.status == IngestionStatus.COMPLETED and job.attempts == 1
        assert job.filing.status == FilingStatus.COMPLETED and job.filing.fiscal_year == 2025
        assert all(service.storage.exists(path) for path in service.paths(CIK, ACCESSION))
        assert service.storage.read_json(service.paths(CIK, ACCESSION)[2])
        assert service.queue(db, get_company(db, "AAPL"), METADATA).id == job_id
        assert db.scalar(select(func.count()).select_from(Filing)) == 1
        assert db.scalar(select(func.count()).select_from(IngestionJob)) == 1
    service.sec.download_filing.assert_called_once()


def test_failed_ingestion_and_retry(pipeline):
    service, factory = pipeline
    service.sec.download_filing.side_effect = AppError(503, "SEC_ACCESS_DENIED", "SEC denied the request")
    with factory() as db:
        job_id = service.queue(db, get_company(db, "AAPL"), METADATA).id
    service.run(job_id)
    with factory() as db:
        job = db.get(IngestionJob, job_id)
        assert job.status == IngestionStatus.FAILED and job.filing.status == FilingStatus.FAILED
        assert job.error_code == "SEC_ACCESS_DENIED" and job.completed_at
        assert not service.storage.exists(service.paths(CIK, ACCESSION)[2])
        retry = service.queue(db, get_company(db, "AAPL"), METADATA)
        assert retry.id == job_id and retry.status == IngestionStatus.QUEUED
    service.sec.download_filing.side_effect = None
    service.run(job_id)
    with factory() as db:
        job = db.get(IngestionJob, job_id)
        assert job.status == IngestionStatus.COMPLETED and job.attempts == 2
        assert job.error_code is None


@pytest.fixture
def api_client(pipeline):
    service, factory = pipeline
    def db_dependency():
        with factory() as db:
            yield db
    app.dependency_overrides[get_db] = db_dependency
    app.dependency_overrides[get_ingestion_service] = lambda: service
    app.dependency_overrides[get_settings] = lambda: service.settings
    try:
        app.dependency_overrides[current_user] = lambda: User(role=UserRole.ADMIN)
        with TestClient(app, client=("127.0.0.1", 50000)) as client:
            yield client, service
    finally:
        app.dependency_overrides.clear()


def test_api_endpoints_and_validation(api_client):
    client, service = api_client
    assert len(client.get("/api/companies").json()) == 5
    assert client.get("/api/companies/goog").json()["ticker"] == "GOOGL"
    assert client.get("/api/companies/AAPL/filings?limit=0").status_code == 422
    assert client.get("/api/companies/AAPL/filings?form_type=8-K").status_code == 422
    assert client.get("/api/companies/AAPL/filings").json()[0]["fiscal_year"] is None
    assert client.post("/api/documents/ingest", json={"ticker": "AAPL", "accession_number": "../bad"}).status_code == 422
    response = client.post("/api/documents/ingest", json={"ticker": "AAPL"})
    assert response.status_code == 202
    job_id = response.json()["id"]
    job = client.get(f"/api/ingestion/{job_id}").json()
    assert job["status"] == "completed"
    assert len(client.get("/api/documents?ticker=AAPL&status=completed").json()) == 1
    detail = client.get(f"/api/documents/{job['filing_id']}").json()
    assert detail["ingestion_jobs"][0]["id"] == job_id
    assert client.post("/api/documents/ingest", json={"ticker": "AAPL"}).json()["id"] == job_id
    service.settings.ingestion_enabled = False
    assert client.post("/api/documents/ingest", json={"ticker": "AAPL"}).status_code == 403
