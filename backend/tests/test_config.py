from pathlib import Path

import pytest
from pydantic import ValidationError
from sqlalchemy import make_url

from app.config import BACKEND_DIR, Settings


def test_dotenv_independent_of_working_directory(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    assert Path(Settings.model_config["env_file"]) == BACKEND_DIR / ".env"
    env_file = tmp_path / "test.env"
    env_file.write_text('APP_NAME="Test FinSight"\nDB_PORT=3308\nCORS_ORIGINS=["http://example.test"]\n')
    for key in ("APP_NAME", "DB_PORT", "CORS_ORIGINS"):
        monkeypatch.delenv(key, raising=False)
    settings = Settings(_env_file=env_file)
    assert settings.app_name == "Test FinSight"
    assert settings.db_port == 3308
    assert settings.cors_origins == ["http://example.test"]


def test_environment_overrides_dotenv(tmp_path, monkeypatch):
    env_file = tmp_path / "test.env"
    env_file.write_text("APP_ENV=testing\n")
    monkeypatch.setenv("APP_ENV", "development")
    assert Settings(_env_file=env_file).app_env == "development"


def test_url_preserves_special_password():
    secret = "fake@:/?#%+ password"
    settings = Settings(_env_file=None, db_password=secret, db_name="test_db", db_user="test_user")
    url = settings.database_url
    assert url.drivername == "mysql+pymysql"
    assert url.password == secret
    assert make_url(url.render_as_string(hide_password=False)).password == secret
    assert secret not in str(url)
    assert secret not in repr(settings)


def test_ai_keys_optional(monkeypatch):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    settings = Settings(_env_file=None)
    assert not settings.groq_api_key.get_secret_value()
    assert not settings.google_api_key.get_secret_value()


def test_wildcard_cors_rejected():
    with pytest.raises(ValidationError):
        Settings(_env_file=None, cors_origins=["*"])
