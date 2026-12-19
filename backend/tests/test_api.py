from unittest.mock import Mock
from uuid import UUID

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError

from app.config import get_settings
from app.core.exceptions import AppError
from app.database.session import get_db
from app.main import app


@pytest.fixture
def client():
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


def test_root(client):
    response = client.get("/")
    assert response.status_code == 200
    assert response.json() == {
        "application": get_settings().app_name,
        "version": "0.1.0",
        "status": "running",
        "message": "Backend running successfully",
    }
    UUID(response.headers["X-Request-ID"])


def test_health_does_not_require_db(client):
    def unavailable():
        pytest.fail("Liveness must not access the database")

    app.dependency_overrides[get_db] = unavailable
    assert client.get("/health").json() == {"status": "healthy"}


def test_ready(client):
    db = Mock()
    app.dependency_overrides[get_db] = lambda: db
    response = client.get("/ready")
    assert response.status_code == 200
    assert response.json() == {"status": "ready"}
    assert str(db.execute.call_args.args[0]) == "SELECT 1"


def assert_error(response, status, code):
    assert response.status_code == status
    body = response.json()
    assert body["code"] == code
    assert body["request_id"] == response.headers["X-Request-ID"]
    assert "sensitive-test-value" not in response.text


def test_ready_database_failure(client):
    db = Mock()
    db.execute.side_effect = OperationalError("SELECT 1", {}, Exception("sensitive-test-value"))
    app.dependency_overrides[get_db] = lambda: db
    response = client.get("/ready", headers={"Origin": get_settings().cors_origins[0]})
    assert_error(response, 503, "DATABASE_UNAVAILABLE")
    assert response.headers["Access-Control-Allow-Origin"] == get_settings().cors_origins[0]


def test_request_validation_error(client):
    def invalid_dependency(number: int):
        return number

    app.dependency_overrides[get_db] = invalid_dependency
    assert_error(client.get("/ready?number=sensitive-test-value"), 422, "VALIDATION_ERROR")


@pytest.mark.parametrize(
    "exc,status,code",
    [
        (HTTPException(401, detail="sensitive-test-value", headers={"WWW-Authenticate": "Bearer"}), 401, "HTTP_ERROR"),
        (AppError(409, "CONFLICT", "Conflict"), 409, "CONFLICT"),
        (RuntimeError("sensitive-test-value"), 500, "INTERNAL_ERROR"),
    ],
)
def test_error_handlers(client, exc, status, code):
    def fail():
        raise exc

    app.dependency_overrides[get_db] = fail
    origin = get_settings().cors_origins[0]
    response = client.get("/ready", headers={"Origin": origin})
    assert_error(response, status, code)
    assert response.headers["Access-Control-Allow-Origin"] == origin
    if status == 401:
        assert response.headers["WWW-Authenticate"] == "Bearer"


def test_not_found(client):
    assert_error(client.get("/missing"), 404, "HTTP_ERROR")


def test_cors_preflight(client):
    origin = get_settings().cors_origins[0]
    response = client.options("/health", headers={"Origin": origin, "Access-Control-Request-Method": "GET"})
    assert response.status_code == 200
    assert response.headers["Access-Control-Allow-Origin"] == origin
    assert response.headers["Access-Control-Allow-Credentials"] == "true"
    UUID(response.headers["X-Request-ID"])


def test_cors_rejects_disallowed_origin(client):
    response = client.options("/health", headers={
        "Origin": "https://untrusted.example", "Access-Control-Request-Method": "GET"
    })
    assert response.status_code == 400
    assert "Access-Control-Allow-Origin" not in response.headers


def test_swagger(client):
    assert client.get("/docs").status_code == 200
    assert "/ready" in client.get("/openapi.json").json()["paths"]
