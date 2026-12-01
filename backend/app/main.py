"""FastAPI application factory for AirScope Lab."""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.routes import analysis, health, licenses, locations, runs, sensors, workspaces
from app.core.config import Settings, get_settings
from app.core.database import create_db_engine, create_session_factory
from app.core.exceptions import AirScopeError
from app.core.logging import configure_logging, redact_sensitive_text
from app.core.migrations import run_migrations
from app.core.rate_limit import InboundSlidingWindowLimiter
from app.ingestion.client import OpenAQAdapter
from app.ingestion.repository import MeasurementRepository
from app.ingestion.schemas import ErrorEnvelope
from app.workspace.repository import WorkspaceRepository
from app.workspace.service import ResearchWorkspaceService


def create_app(
    settings: Settings | None = None,
    *,
    adapter_factory: Callable[[Settings], OpenAQAdapter] | None = None,
) -> FastAPI:
    """Create and configure a FastAPI application instance."""
    resolved_settings = settings or get_settings()
    secrets = (
        [resolved_settings.get_openaq_api_key_secret()]
        if resolved_settings.has_openaq_api_key
        else []
    )
    app_logger = configure_logging(level=resolved_settings.log_level, secrets=secrets)

    db_engine = create_db_engine(resolved_settings.database_url)
    run_migrations(db_engine)
    session_factory = create_session_factory(db_engine)
    repository = MeasurementRepository(session_factory)
    workspace_repository = WorkspaceRepository(session_factory)

    adapter = (
        adapter_factory(resolved_settings)
        if adapter_factory is not None
        else OpenAQAdapter(resolved_settings)
    )
    workspace_service = ResearchWorkspaceService(
        workspace_repo=workspace_repository,
        measurement_repo=repository,
        adapter=adapter,
    )
    inbound_limiter = InboundSlidingWindowLimiter(
        max_requests_per_minute=resolved_settings.backend_rate_limit_per_minute
    )

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        app_logger.info("AirScope Lab backend starting in env=%s", resolved_settings.airscope_env)
        try:
            yield
        finally:
            adapter.close()
            db_engine.dispose()
            app_logger.info("AirScope Lab backend shutdown complete")

    app = FastAPI(
        title="AirScope Lab API",
        version="0.5.0",
        description=(
            "Independent open-source air-quality data quality, analytics, and "
            "reproducible research API powered by official OpenAQ API v3."
        ),
        lifespan=lifespan,
    )
    app.state.settings = resolved_settings
    app.state.adapter = adapter
    app.state.inbound_limiter = inbound_limiter
    app.state.db_engine = db_engine
    app.state.repository = repository
    app.state.workspace_repository = workspace_repository
    app.state.workspace_service = workspace_service

    app.add_middleware(
        CORSMiddleware,
        allow_origins=resolved_settings.cors_origin_list,
        allow_credentials=False,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Content-Type"],
    )

    @app.middleware("http")
    async def enforce_inbound_rate_limit(request: Request, call_next: Callable):
        if request.url.path == "/api/v1/health":
            return await call_next(request)
        client_host = request.client.host if request.client else "unknown"
        allowed, retry_after = inbound_limiter.allow(client_host)
        if not allowed:
            return JSONResponse(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                headers={"Retry-After": str(retry_after)},
                content=ErrorEnvelope(
                    error_code="backend_rate_limit_exceeded",
                    message="Too many requests to AirScope backend; please retry shortly.",
                    details={"retry_after_seconds": retry_after},
                ).model_dump(),
            )
        return await call_next(request)

    @app.exception_handler(AirScopeError)
    async def handle_airscope_error(_request: Request, exc: AirScopeError) -> JSONResponse:
        safe_msg = redact_sensitive_text(exc.message, secrets)
        return JSONResponse(
            status_code=exc.status_code,
            content=ErrorEnvelope(
                error_code=exc.error_code,
                message=safe_msg,
                details=exc.details,
            ).model_dump(),
        )

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(
        _request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            content=ErrorEnvelope(
                error_code="validation_error",
                message="Request validation failed.",
                details={"errors": exc.errors()},
            ).model_dump(),
        )

    @app.exception_handler(Exception)
    async def handle_unexpected_error(_request: Request, exc: Exception) -> JSONResponse:
        logging.getLogger("airscope.api").error("Unhandled exception: %s", type(exc).__name__)
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content=ErrorEnvelope(
                error_code="internal_error",
                message="An unexpected internal server error occurred.",
            ).model_dump(),
        )

    app.include_router(health.router, prefix="/api/v1")
    app.include_router(locations.router, prefix="/api/v1")
    app.include_router(sensors.router, prefix="/api/v1")
    app.include_router(analysis.router, prefix="/api/v1")
    app.include_router(workspaces.router, prefix="/api/v1")
    app.include_router(runs.router, prefix="/api/v1")
    app.include_router(licenses.router, prefix="/api/v1")

    return app


app = create_app()
