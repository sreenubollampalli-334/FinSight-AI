from contextlib import contextmanager
from contextvars import ContextVar
from time import monotonic

from app.core.exceptions import AppError

_deadline: ContextVar[float | None] = ContextVar("research_execution_deadline", default=None)


@contextmanager
def deadline_scope(deadline: float):
    token = _deadline.set(deadline)
    try:
        yield
    finally:
        _deadline.reset(token)


def check_deadline() -> float | None:
    limit = _deadline.get()
    if limit is None:
        return None
    remaining = limit - monotonic()
    if remaining <= 0:
        raise AppError(504, "RESEARCH_TIMEOUT", "Research execution deadline was reached")
    return remaining
