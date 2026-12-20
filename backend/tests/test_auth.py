from secrets import token_urlsafe

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from app.auth.service import decode_access, digest
from app.auth.service import check_csrf
from app.core.exceptions import AppError
from app.config import Settings, get_settings
from app.database.base import Base
from app.database.session import get_db
from app.main import app
from app.models import RefreshToken, User
from app.services.research_service import ResearchService, get_research_service


@pytest.mark.parametrize("cookie,header", [("é" * 64, "é" * 64), ("a" * 63, "a" * 63), ("b" * 64, "a" * 64)])
def test_malformed_csrf_values_are_rejected(cookie, header):
    settings = Settings(_env_file=None, jwt_secret=token_urlsafe(48))
    with pytest.raises(AppError) as error:
        check_csrf("fixture-token", cookie, header, settings)
    assert error.value.code == "CSRF_INVALID"


def test_api_security_headers(auth_client):
    client, _, _ = auth_client
    result = client.get("/api/auth/me")
    assert result.status_code == 401
    assert result.headers["cache-control"] == "no-store"
    assert result.headers["x-content-type-options"] == "nosniff"
    assert result.headers["x-frame-options"] == "DENY"
    assert result.headers["referrer-policy"] == "no-referrer"


@pytest.fixture
def auth_client(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'app.sqlite3'}")
    Base.metadata.create_all(engine)
    sessions = sessionmaker(bind=engine, expire_on_commit=False)
    from app.api.routes.auth import attempts
    attempts.clear()
    settings = Settings(_env_file=None, jwt_secret=token_urlsafe(48), ai_enabled=True,
                        checkpoint_db_path=tmp_path / "checkpoints.sqlite3")
    service = ResearchService(settings, sessions)
    def db_session():
        with sessions() as db:
            yield db
    app.dependency_overrides.update({get_db: db_session, get_settings: lambda: settings,
                                     get_research_service: lambda: service})
    try:
        with TestClient(app) as client:
            yield client, sessions, settings
    finally:
        app.dependency_overrides.clear()
        engine.dispose()


def test_registration_login_rotation_reuse_logout(auth_client):
    client, sessions, settings = auth_client
    body = {"email": "Alice@example.com", "full_name": "Alice", "password": "complicated passphrase"}
    assert client.post("/api/auth/register", json={**body, "role": "ADMIN"}).status_code == 422
    assert client.post("/api/auth/register", json={**body, "password": "short"}).status_code == 422
    registration = client.post("/api/auth/register", json=body)
    assert registration.status_code == 201
    assert registration.json()["email"] == "alice@example.com"
    assert registration.json()["role"] == "USER"
    assert "password_hash" not in registration.json()
    assert client.post("/api/auth/register", json=body).status_code == 409
    login = client.post("/api/auth/login", json={"email": body["email"], "password": body["password"]})
    assert login.status_code == 200
    token = login.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    assert decode_access(token, settings) == registration.json()["id"]
    assert client.get("/api/auth/me", headers=headers).status_code == 200
    assert client.get("/api/auth/me").status_code == 401
    assert client.get("/api/indexing/status", headers=headers).status_code == 403
    old_refresh = client.cookies["finsight_refresh"]
    old_csrf = client.cookies["finsight_csrf"]
    with sessions() as db:
        row = db.scalar(select(RefreshToken))
        assert row.token_hash == digest(old_refresh)
        user = db.scalar(select(User))
        assert user.password_hash.startswith("$argon2")
    assert client.post("/api/auth/refresh").status_code == 403
    rotated = client.post("/api/auth/refresh", headers={"X-CSRF-Token": old_csrf})
    assert rotated.status_code == 200
    new_refresh = client.cookies["finsight_refresh"]
    new_csrf = client.cookies["finsight_csrf"]
    assert new_refresh != old_refresh
    client.cookies.clear()
    client.cookies.set("finsight_refresh", old_refresh)
    client.cookies.set("finsight_csrf", old_csrf)
    assert client.post("/api/auth/refresh", headers={"X-CSRF-Token": old_csrf}).status_code == 401
    client.cookies.clear()
    client.cookies.set("finsight_refresh", new_refresh)
    client.cookies.set("finsight_csrf", new_csrf)
    assert client.post("/api/auth/refresh", headers={"X-CSRF-Token": new_csrf}).status_code == 401
    client.cookies.clear()
    login = client.post("/api/auth/login", json={"email": body["email"], "password": body["password"]})
    assert login.status_code == 200
    csrf = client.cookies["finsight_csrf"]
    assert client.post("/api/auth/logout", headers={"X-CSRF-Token": csrf}).status_code == 204
    assert client.post("/api/auth/refresh", headers={"X-CSRF-Token": csrf}).status_code == 401


def test_auth_origin_and_request_size(auth_client):
    client, _, _ = auth_client
    body = {"email": "origin@example.com", "full_name": "Origin", "password": "complicated passphrase"}
    assert client.post("/api/auth/register", json=body, headers={"Origin": "https://evil.example"}).status_code == 403
    assert client.post("/api/auth/register", content=b"x"*70000).status_code == 413

def test_invalid_tokens_and_inactive_account(auth_client):
    from datetime import datetime, timedelta, timezone
    import jwt
    client, sessions, settings = auth_client
    email = "inactive@example.com"
    password = "Long and different password"
    assert client.post("/api/auth/register", json={"email": email, "full_name": "Inactive", "password": password}).status_code == 201
    assert client.post("/api/auth/login", json={"email": email, "password": "bad password"}).status_code == 401
    login = client.post("/api/auth/login", json={"email": email, "password": password}).json()
    token = login["access_token"]
    key = settings.jwt_secret.get_secret_value()
    claims = jwt.decode(token, key, algorithms=[settings.jwt_algorithm], audience=settings.jwt_audience, issuer=settings.jwt_issuer)
    for changed in ({"type": "refresh"}, {"exp": datetime.now(timezone.utc) - timedelta(seconds=5)},
                    {"iss": "untrusted"}, {"aud": "untrusted"}):
        invalid = jwt.encode({**claims, **changed}, key, algorithm=settings.jwt_algorithm)
        assert client.get("/api/auth/me", headers={"Authorization": "Bearer " + invalid}).status_code == 401
    forged = jwt.encode(claims, token_urlsafe(48), algorithm=settings.jwt_algorithm)
    assert client.get("/api/auth/me", headers={"Authorization": "Bearer " + forged}).status_code == 401
    with sessions() as db:
        user = db.scalar(select(User).where(User.email == email))
        user.is_active = False
        db.commit()
    assert client.get("/api/auth/me", headers={"Authorization": "Bearer " + token}).status_code == 401
    assert client.post("/api/auth/login", json={"email": email, "password": password}).status_code == 401


def test_cookie_configuration(auth_client):
    from app.api.routes.auth import cookie_options
    _, _, settings = auth_client
    assert cookie_options(settings.model_copy(update={"app_env": "production"}))["secure"] is True
    assert cookie_options(settings)["samesite"] == "lax"
