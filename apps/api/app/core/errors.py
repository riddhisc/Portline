import logging

from fastapi import HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.core.logging import request_id_ctx


class AppError(Exception):
    def __init__(
        self, code: str, message: str, status_code: int = 400, headers: dict[str, str] | None = None
    ) -> None:
        self.code = code
        self.message = message
        self.status_code = status_code
        self.headers = headers or {}
        super().__init__(message)


def error_body(code: str, message: str) -> dict[str, str]:
    return {
        "code": code,
        "message": message,
        "trace_id": request_id_ctx.get(),
    }


async def app_error_handler(_request: Request, exc: AppError) -> JSONResponse:
    return JSONResponse(
        status_code=exc.status_code,
        content=error_body(exc.code, exc.message),
        headers=exc.headers or None,
    )


async def http_error_handler(_request: Request, exc: HTTPException) -> JSONResponse:
    detail = exc.detail if isinstance(exc.detail, str) else "Request failed"
    return JSONResponse(
        status_code=exc.status_code,
        content=error_body(f"http_{exc.status_code}", detail),
    )


async def validation_error_handler(_request: Request, exc: RequestValidationError) -> JSONResponse:
    errors = exc.errors()
    first = errors[0] if errors else {}
    loc = ".".join(str(x) for x in first.get("loc", []))
    msg = f"{loc}: {first.get('msg', 'Invalid input')}" if loc else "Invalid request payload"
    return JSONResponse(status_code=422, content=error_body("validation_error", msg))


async def unhandled_error_handler(_request: Request, _exc: Exception) -> JSONResponse:
    return JSONResponse(
        status_code=500,
        content=error_body("internal_error", "An unexpected error occurred."),
    )


async def data_error_handler(_request: Request, exc: Exception) -> JSONResponse:
    """A value the database cannot store (too long, wrong format) is the caller's problem: 422, not 500."""
    logging.getLogger("portline.api").warning("Rejected value the database cannot store: %s", type(exc).__name__)
    return JSONResponse(
        status_code=422,
        content=error_body("invalid_value", "A value is too long or in the wrong format for its field."),
    )
