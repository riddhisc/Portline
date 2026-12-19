import asyncio
import contextlib
import logging
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.exc import DataError

from app.core.config import get_settings
from app.core.errors import (
    AppError,
    app_error_handler,
    data_error_handler,
    http_error_handler,
    unhandled_error_handler,
    validation_error_handler,
)
from app.core.logging import configure_logging, request_id_ctx
from app.core.ratelimit import limit_ip
from app.db.session import get_session_factory
from app.routers import admin_api, auth, documents, health, integrations, jobs, shipments, trucks
from app.services.outbox import dispatch_outbox_events

logger = logging.getLogger("portline.api")


def run_outbox_tick() -> int:
    """One worker pass: deliver due outbox events using a fresh DB session."""
    db = get_session_factory()()
    try:
        return dispatch_outbox_events(db)
    finally:
        db.close()


def run_document_maintenance_tick() -> dict[str, int]:
    from app.routers.documents import get_storage
    from app.services.documents import run_document_maintenance

    db = get_session_factory()()
    try:
        return run_document_maintenance(db, get_storage())
    finally:
        db.close()


async def _document_maintenance_loop(interval: float) -> None:
    while True:
        try:
            stats = await asyncio.to_thread(run_document_maintenance_tick)
            if any(stats.values()):
                logger.info("Document maintenance: %s", stats)
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("Document maintenance tick failed")
        await asyncio.sleep(interval)


async def _outbox_worker_loop(interval: float) -> None:
    logger.info("Outbox worker started (interval %.1fs)", interval)
    while True:
        try:
            await asyncio.to_thread(run_outbox_tick)
        except asyncio.CancelledError:
            raise
        except Exception:  # never let the worker die
            logger.exception("Outbox worker tick failed")
        await asyncio.sleep(interval)


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    task: asyncio.Task[None] | None = None
    if settings.outbox_worker_enabled:
        task = asyncio.create_task(
            _outbox_worker_loop(max(1.0, float(settings.outbox_worker_interval_seconds)))
        )
    doc_task: asyncio.Task[None] | None = None
    if settings.outbox_worker_enabled:  # same switch: the worker process runs both loops
        doc_task = asyncio.create_task(
            _document_maintenance_loop(max(60.0, float(settings.document_maintenance_interval_seconds)))
        )
    try:
        yield
    finally:
        for t in (task, doc_task):
            if t is not None:
                t.cancel()
                with contextlib.suppress(asyncio.CancelledError):
                    await t


def create_app() -> FastAPI:
    settings = get_settings()
    configure_logging(settings.log_level)

    app = FastAPI(title=settings.app_name, version="0.1.0", lifespan=lifespan)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=["Retry-After"],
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
    app.add_exception_handler(DataError, data_error_handler)
    app.add_exception_handler(Exception, unhandled_error_handler)

    # Mount routers with both /api prefix and root for full proxy & direct compatibility.
    # Every router except health gets a per-visitor-IP limit, checked before anything else runs.
    app.include_router(health.router)
    app.include_router(health.router, prefix="/api")
    for router in (auth.router, shipments.router, trucks.router, documents.router, jobs.router,
                   integrations.router, admin_api.router):
        app.include_router(router, dependencies=[Depends(limit_ip("api"))])
        app.include_router(router, prefix="/api", dependencies=[Depends(limit_ip("api"))])

    return app


app = create_app()
