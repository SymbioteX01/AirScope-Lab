"""Sensor metadata and historical measurement retrieval endpoints."""

from __future__ import annotations

from datetime import UTC, date, datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Path, Query

from app.api.deps import get_openaq_adapter
from app.ingestion.client import OpenAQAdapter
from app.ingestion.schemas import (
    APIEnvelope,
    NormalizedMeasurement,
    NormalizedSensorSummary,
)

router = APIRouter(prefix="/sensors", tags=["sensors"])

_MAX_OPENAQ_ID = (1 << 31) - 1


def _to_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


@router.get("/{sensor_id}", response_model=APIEnvelope[NormalizedSensorSummary])
def get_sensor(
    adapter: Annotated[OpenAQAdapter, Depends(get_openaq_adapter)],
    sensor_id: Annotated[int, Path(ge=1, le=_MAX_OPENAQ_ID)],
) -> APIEnvelope[NormalizedSensorSummary]:
    """Retrieve sensor metadata, coverage, and lifetime summary statistics."""
    result = adapter.get_sensor(sensor_id)
    return APIEnvelope(data=result.items, provenance=result.provenance)


@router.get("/{sensor_id}/measurements", response_model=APIEnvelope[list[NormalizedMeasurement]])
def list_sensor_measurements(
    adapter: Annotated[OpenAQAdapter, Depends(get_openaq_adapter)],
    sensor_id: Annotated[int, Path(ge=1, le=_MAX_OPENAQ_ID)],
    data: Literal["measurements", "hours", "days", "years"] = "hours",
    rollup: Literal[
        "hourly",
        "daily",
        "monthly",
        "yearly",
        "hourofday",
        "dayofweek",
        "monthofyear",
    ]
    | None = None,
    datetime_from: Annotated[
        datetime | None,
        Query(description="UTC/ISO-8601 start timestamp for 'measurements' or 'hours'."),
    ] = None,
    datetime_to: Annotated[
        datetime | None,
        Query(description="UTC/ISO-8601 end timestamp for 'measurements' or 'hours'."),
    ] = None,
    date_from: Annotated[
        date | None,
        Query(description="Start date YYYY-MM-DD for 'days' or 'years'."),
    ] = None,
    date_to: Annotated[
        date | None,
        Query(description="End date YYYY-MM-DD for 'days' or 'years'."),
    ] = None,
    page: Annotated[int, Query(ge=1, le=1000)] = 1,
    limit: Annotated[int, Query(ge=1, le=1000)] = 1000,
    max_pages: Annotated[int, Query(ge=1, le=20)] = 1,
) -> APIEnvelope[list[NormalizedMeasurement]]:
    """Retrieve normalized historical measurements for a sensor with full provenance."""
    result = adapter.list_measurements(
        sensor_id=sensor_id,
        data=data,
        rollup=rollup,
        datetime_from=_to_utc(datetime_from),
        datetime_to=_to_utc(datetime_to),
        date_from=date_from,
        date_to=date_to,
        page=page,
        limit=limit,
        max_pages=max_pages,
    )
    return APIEnvelope(data=result.items, meta=result.meta, provenance=result.provenance)
