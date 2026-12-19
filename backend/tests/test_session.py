from unittest.mock import Mock

import pytest

from app.database import session


@pytest.fixture
def fake_session(monkeypatch):
    db = Mock()
    monkeypatch.setattr(session, "SessionLocal", lambda: db)
    return db


def test_session_closes_on_success(fake_session):
    dependency = session.get_db()
    assert next(dependency) is fake_session
    with pytest.raises(StopIteration):
        next(dependency)
    fake_session.close.assert_called_once()
    fake_session.rollback.assert_not_called()


def test_session_rolls_back_and_closes_on_error(fake_session):
    dependency = session.get_db()
    next(dependency)
    with pytest.raises(ValueError):
        dependency.throw(ValueError("test error"))
    fake_session.rollback.assert_called_once()
    fake_session.close.assert_called_once()
