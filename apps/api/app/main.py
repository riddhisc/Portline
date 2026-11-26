import logging
import uuid
from collections.abc import Awaitable, Callable

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import get_settings
from app.core.errors import (
    AppError,
    app_error_handler,
    http_error_handler,
    unhandled_error_handler,
    validation_error_handler,
)
from app.core.logging import configure_logging, request_id_ctx
from app.routers import admin_api, auth, documents, health, integrations, jobs, shipments, trucks

logger = logging.getLogger("portline.api")


def create_app() -> FastAPI:
    settings = get_settings()
    configure_logging(settings.log_level)

    app = FastAPI(title=settings.app_name, version="0.1.0")

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def request_id_middleware(
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        rid = request.headers.get("X-Request-ID") or uuid.uuid4().hex[:12]
        token = request_id_ctx.set(rid)
        try:
            response = await call_next(request)
            response.headers["X-Request-ID"] = rid
            logger.info("%s %s -> %s", request.method, request.url.path, response.status_code)
            return response
        finally:
            request_id_ctx.reset(token)

    app.add_exception_handler(AppError, app_error_handler)  # type: ignore[arg-type]
    app.add_exception_handler(HTTPException, http_error_handler)  # type: ignore[arg-type]
    app.add_exception_handler(RequestValidationError, validation_error_handler)  # type: ignore[arg-type]
    app.add_exception_handler(Exception, unhandled_error_handler)

    # Mount routers with both /api prefix and root for full proxy & direct compatibility
    app.include_router(health.router)
    app.include_router(health.router, prefix="/api")
    app.include_router(auth.router)
    app.include_router(auth.router, prefix="/api")
    app.include_router(shipments.router)
    app.include_router(shipments.router, prefix="/api")
    app.include_router(trucks.router)
    app.include_router(trucks.router, prefix="/api")
    app.include_router(documents.router)
    app.include_router(documents.router, prefix="/api")
    app.include_router(jobs.router)
    app.include_router(jobs.router, prefix="/api")
    app.include_router(integrations.router)
    app.include_router(integrations.router, prefix="/api")
    app.include_router(admin_api.router)
    app.include_router(admin_api.router, prefix="/api")

    return app


app = create_app()
