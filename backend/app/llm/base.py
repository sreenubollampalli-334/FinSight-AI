from collections.abc import Callable
from time import sleep
from typing import Protocol, TypeVar

from pydantic import BaseModel, ValidationError

from app.core.exceptions import AppError
from app.core.execution_deadline import check_deadline

T = TypeVar("T")


class LLMProvider(Protocol):
    model_id: str

    def generate(self, messages: list[tuple[str, str]], schema: type[BaseModel]) -> BaseModel: ...


def provider_call(call: Callable[[], T], provider: str, retries: int) -> T:
    """Translate provider failures without exposing their request/response payloads."""
    for attempt in range(retries + 1):
        try:
            check_deadline()
            return call()
        except AppError:
            raise
        except Exception as exc:
            # LangChain's Gemini embedding adapter wraps SDK errors with __cause__.
            current = exc
            chain = []
            while current is not None and all(current is not item for item in chain):
                chain.append(current)
                current = current.__cause__
            source = next((item for item in reversed(chain) if
                           getattr(item, "status_code", None) or getattr(item, "code", None)), chain[-1])
            status = getattr(source, "status_code", None) or getattr(source, "code", None)
            name = " ".join(type(item).__name__.lower() for item in chain)
            if status in (401, 403) or "authentication" in name or "permissiondenied" in name:
                raise AppError(503, f"{provider}_AUTH", "AI provider credentials were rejected") from None
            if status == 404 or "notfound" in name:
                raise AppError(503, f"{provider}_MODEL_NOT_FOUND", "Configured AI model is unavailable") from None
            if status == 400 or "badrequest" in name:
                raise AppError(502, f"{provider}_INVALID_REQUEST", "AI provider rejected the request") from None
            if any(isinstance(item, ValidationError) for item in chain) or "outputparser" in name:
                raise AppError(502, f"{provider}_INVALID_RESPONSE", "AI provider returned invalid structured data") from None
            if status == 429 or "ratelimit" in name or "resourceexhausted" in name:
                error = AppError(429, f"{provider}_RATE_LIMIT", "AI provider quota or rate limit was exceeded")
            elif "timeout" in name or "deadlineexceeded" in name:
                error = AppError(504, f"{provider}_TIMEOUT", "AI provider request timed out")
            elif isinstance(status, int) and status >= 500 or "connection" in name or "transport" in name:
                error = AppError(503, f"{provider}_UNAVAILABLE", "AI provider is temporarily unavailable")
            else:
                raise AppError(502, f"{provider}_FAILED", "AI provider request failed") from None
            response = getattr(source, "response", None)
            retry_after = 0.0
            if response is not None:
                try:
                    retry_after = float(response.headers.get("Retry-After", 0))
                except (ValueError, TypeError, AttributeError):
                    retry_after = 0
            if attempt == retries or retry_after > 30:
                raise error from None
            sleep(max(2 ** attempt, retry_after))
    raise RuntimeError("Provider retry loop exhausted")
