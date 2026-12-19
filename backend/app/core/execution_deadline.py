from contextlib import contextmanager
from contextvars import ContextVar
from time import monotonic

from app.core.exceptions import AppError

_cancelled = ContextVar("research_cancelled", default=None)

_deadline: ContextVar[float | None] = ContextVar("research_execution_deadline", default=None)


@contextmanager
def deadline_scope(deadline: float, cancelled=None):
    token = _deadline.set(deadline)
    cancel_token = _cancelled.set(cancelled)
    try:
        yield
    finally:
        _deadline.reset(token)
        _cancelled.reset(cancel_token)


def check_deadline() -> float | None:
    cancelled = _cancelled.get()
    if cancelled and cancelled():
        raise AppError(409, "RESEARCH_CANCELLED", "Research cancellation was requested")
    limit = _deadline.get()
    if limit is None:
        return None
    remaining = limit - monotonic()
    if remaining <= 0:
        raise AppError(504, "RESEARCH_TIMEOUT", "Research execution deadline was reached")
    return remaining
