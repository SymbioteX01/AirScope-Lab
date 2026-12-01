"""Location discovery, station sensor listing, and latest reading endpoints."""

from __future__ import annotations

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Path, Query

from app.api.deps import get_openaq_adapter
from app.core.exceptions import ValidationInputError
from app.ingestion.client import OpenAQAdapter
from app.ingestion.schemas import (
    APIEnvelope,
    NormalizedLatestReading,
    NormalizedLocation,
    NormalizedSensorSummary,
)

router = APIRouter(prefix="/locations", tags=["locations"])

_MAX_OPENAQ_ID = (1 << 31) - 1


def _parse_bbox(raw_bbox: str | None) -> tuple[float, float, float, float] | None:
    if raw_bbox is None:
        return None
    parts = [p.strip() for p in raw_bbox.split(",")]
    if len(parts) != 4:
        raise ValidationInputError(
            "bbox must be 4 comma-separated numbers: min_lon,min_lat,max_lon,max_lat."
        )
    try:
        min_lon, min_lat, max_lon, max_lat = (float(p) for p in parts)
    except ValueError as exc:
        raise ValidationInputError("bbox values must be numeric.") from exc
    if not (-180 <= min_lon < max_lon <= 180 and -90 <= min_lat < max_lat <= 90):
        raise ValidationInputError("bbox coordinates are out of range or inverted.")
    return (min_lon, min_lat, max_lon, max_lat)


def _parse_int_list(raw_ids: str | None) -> list[int] | None:
    if raw_ids is None:
        return None
    values: list[int] = []
    for part in raw_ids.split(","):
        text = part.strip()
        if not text:
            continue
        try:
            num = int(text)
        except ValueError as exc:
            raise ValidationInputError("parameters_id must be comma-separated integers.") from exc
        if num < 1 or num > _MAX_OPENAQ_ID:
            raise ValidationInputError("parameters_id values must be positive 32-bit integers.")
        values.append(num)
    return values or None


@router.get("", response_model=APIEnvelope[list[NormalizedLocation]])
def list_locations(
    adapter: Annotated[OpenAQAdapter, Depends(get_openaq_adapter)],
    preset: Annotated[
        Literal["pune", "maharashtra", "india"] | None,
        Query(description="India-first geographic research preset."),
    ] = None,
    iso: Annotated[
        str | None,
        Query(pattern="^[A-Z]{2}$", description="ISO 3166-1 alpha-2 country code (default IN)."),
    ] = "IN",
    lat: Annotated[float | None, Query(ge=-90.0, le=90.0)] = None,
    lon: Annotated[float | None, Query(ge=-180.0, le=180.0)] = None,
    radius: Annotated[int | None, Query(ge=1, le=25000)] = None,
    bbox: Annotated[
        str | None,
        Query(description="Bounding box as min_lon,min_lat,max_lon,max_lat."),
    ] = None,
    parameters_id: Annotated[
        str | None,
        Query(description="Comma-separated OpenAQ parameter IDs."),
    ] = None,
    monitor: bool | None = None,
    mobile: bool | None = None,
    page: Annotated[int, Query(ge=1, le=1000)] = 1,
    limit: Annotated[int, Query(ge=1, le=1000)] = 100,
    max_pages: Annotated[int, Query(ge=1, le=20)] = 1,
) -> APIEnvelope[list[NormalizedLocation]]:
    """List OpenAQ monitoring locations with India-first defaults and provenance."""
    if (lat is None) != (lon is None):
        raise ValidationInputError("Provide both `lat` and `lon` when filtering by coordinates.")
    coordinates = (lat, lon) if lat is not None and lon is not None else None
    parsed_bbox = _parse_bbox(bbox)
    parsed_params = _parse_int_list(parameters_id)

    result = adapter.list_locations(
        preset=preset,
        iso=iso,
        coordinates=coordinates,
        radius=radius,
        bbox=parsed_bbox,
        parameters_id=parsed_params,
        monitor=monitor,
        mobile=mobile,
        page=page,
        limit=limit,
        max_pages=max_pages,
    )
    return APIEnvelope(data=result.items, meta=result.meta, provenance=result.provenance)


@router.get("/{location_id}", response_model=APIEnvelope[NormalizedLocation])
def get_location(
    adapter: Annotated[OpenAQAdapter, Depends(get_openaq_adapter)],
    location_id: Annotated[int, Path(ge=1, le=_MAX_OPENAQ_ID)],
) -> APIEnvelope[NormalizedLocation]:
    """Retrieve normalized metadata and freshness for a specific OpenAQ location."""
    result = adapter.get_location(location_id)
    return APIEnvelope(data=result.items, provenance=result.provenance)


@router.get("/{location_id}/sensors", response_model=APIEnvelope[list[NormalizedSensorSummary]])
def get_location_sensors(
    adapter: Annotated[OpenAQAdapter, Depends(get_openaq_adapter)],
    location_id: Annotated[int, Path(ge=1, le=_MAX_OPENAQ_ID)],
) -> APIEnvelope[list[NormalizedSensorSummary]]:
    """Retrieve all sensors associated with an OpenAQ location."""
    result = adapter.get_location_sensors(location_id)
    return APIEnvelope(data=result.items, meta=result.meta, provenance=result.provenance)


@router.get("/{location_id}/latest", response_model=APIEnvelope[list[NormalizedLatestReading]])
def get_location_latest(
    adapter: Annotated[OpenAQAdapter, Depends(get_openaq_adapter)],
    location_id: Annotated[int, Path(ge=1, le=_MAX_OPENAQ_ID)],
) -> APIEnvelope[list[NormalizedLatestReading]]:
    """Retrieve latest measurements at an OpenAQ location without masking missing vs. zero."""
    result = adapter.get_location_latest(location_id)
    return APIEnvelope(data=result.items, meta=result.meta, provenance=result.provenance)
