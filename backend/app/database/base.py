from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    pass


def new_uuid() -> str:
    return str(uuid4())


def utc_now() -> datetime:
    """Return naive UTC for storage in MySQL DATETIME columns."""
    return datetime.now(timezone.utc).replace(tzinfo=None)
