"""Health and runtime configuration status endpoint (never exposes secrets)."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Annotated

import openaq
from fastapi import APIRouter, Depends, Request

from app.api.deps import get_app_settings, get_openaq_adapter
from app.core.config import Settings
from app.core.migrations import get_applied_migrations
from app.ingestion.client import OpenAQAdapter
from app.ingestion.schemas import APIEnvelope

router = APIRouter(tags=["health"])


@router.get("/health", response_model=APIEnvelope[dict[str, object]])
def health_check(
    request: Request,
    settings: Annotated[Settings, Depends(get_app_settings)],
    adapter: Annotated[OpenAQAdapter, Depends(get_openaq_adapter)],
) -> APIEnvelope[dict[str, object]]:
    """Return service readiness, cache state, and rate-limit snapshot without secrets."""
    migrations = get_applied_migrations(request.app.state.db_engine)
    return APIEnvelope(
        data={
            "service": "airscope-lab-backend",
            "version": "0.5.0",
            "environment": settings.airscope_env,
            "timestamp_utc": datetime.now(UTC).isoformat(),
            "openaq_sdk_version": getattr(openaq, "__version__", "unknown"),
            "openaq_configured": settings.has_openaq_api_key,
            "openaq_key_format_valid": settings.has_valid_openaq_key_format,
            "database_backend": request.app.state.db_engine.dialect.name,
            "database_migrations_applied": len(migrations),
            "ai_enabled": settings.ai_enabled,
            "ai_provider": settings.ai_provider,
            "cache": adapter.cache.stats(),
            "rate_limit": adapter.rate_limiter.snapshot(),
        }
    )
