"""Prevent unit-test application lifespans from changing the real research database."""
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.config import Settings
from app.database.base import Base
from app.main import app
from app.services.research_service import ResearchService, get_research_service


@pytest.fixture(autouse=True)
def isolated_lifecycle(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'lifecycle.sqlite3'}")
    Base.metadata.create_all(engine)
    service = ResearchService(Settings(_env_file=None, checkpoint_db_path=tmp_path / "checkpoints.sqlite3"),
                              sessionmaker(bind=engine, expire_on_commit=False))
    app.dependency_overrides[get_research_service] = lambda: service
    try:
        yield
    finally:
        app.dependency_overrides.pop(get_research_service, None)
        service.shutdown()
        engine.dispose()
