import logging
from http import HTTPStatus

from fastapi import Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import SQLAlchemyError
from starlette.exceptions import HTTPException

from app.schemas.errors import ErrorResponse

logger = logging.getLogger("finsight.errors")


class AppError(Exception):
    def __init__(self, status_code: int, code: str, message: str) -> None:
        self.status_code = status_code
        self.code = code
        self.message = message


def error_response(
    request: Request, status: int, code: str, message: str, headers: dict | None = None
) -> JSONResponse:
    body = ErrorResponse(
        code=code, message=message, request_id=request.state.request_id
    )
    return JSONResponse(status_code=status, content=body.model_dump(), headers=headers)


async def app_error_handler(request: Request, exc: AppError) -> JSONResponse:
    return error_response(request, exc.status_code, exc.code, exc.message,
                          {"WWW-Authenticate": "Bearer"} if exc.status_code == 401 else None)


async def validation_error_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
    return error_response(request, 422, "VALIDATION_ERROR", "Invalid request")


async def http_error_handler(request: Request, exc: HTTPException) -> JSONResponse:
    try:
        phrase = HTTPStatus(exc.status_code).phrase
    except ValueError:
        phrase = "HTTP error"
    return error_response(request, exc.status_code, "HTTP_ERROR", phrase, exc.headers)


async def database_error_handler(request: Request, exc: SQLAlchemyError) -> JSONResponse:
    logger.warning("database_error request_id=%s category=%s", request.state.request_id, type(exc).__name__)
    return error_response(request, 503, "DATABASE_UNAVAILABLE", "Database unavailable")


async def unexpected_error_handler(request: Request, exc: Exception) -> JSONResponse:
    logger.error("unexpected_error request_id=%s category=%s", request.state.request_id, type(exc).__name__)
    return error_response(request, 500, "INTERNAL_ERROR", "Internal server error")
