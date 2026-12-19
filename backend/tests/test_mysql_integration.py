import os

import pytest
from sqlalchemy import inspect, text
from sqlalchemy.exc import SQLAlchemyError

from app.database.base import Base
from app.database.session import engine
import app.models

pytestmark = [
    pytest.mark.mysql,
    pytest.mark.skipif(os.getenv("RUN_MYSQL_INTEGRATION") != "1", reason="Opt-in read-only MySQL verification"),
]


@pytest.fixture
def mysql_connection():
    try:
        with engine.connect() as connection:
            yield connection
    except SQLAlchemyError as exc:
        original = getattr(exc, "orig", None)
        args = getattr(original, "args", ())
        code = args[0] if args and isinstance(args[0], int) else "unknown"
        pytest.fail(f"MySQL error: {type(exc).__name__}, driver code {code}", pytrace=False)


def test_mysql_connection(mysql_connection):
    assert mysql_connection.execute(text("SELECT 1")).scalar_one() == 1


def test_mysql_migrated_schema(mysql_connection):
    schema = inspect(mysql_connection)
    assert set(Base.metadata.tables) <= set(schema.get_table_names())
    assert mysql_connection.execute(text("SELECT version_num FROM alembic_version")).scalar_one() == "0001_backend_foundation"
    for name, table in Base.metadata.tables.items():
        assert set(table.columns.keys()) == {column["name"] for column in schema.get_columns(name)}
