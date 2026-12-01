"""Normalization utilities for OpenAQ v3 records, UTC timestamps, and units."""

from __future__ import annotations

import math
from datetime import UTC, datetime
from typing import Any

from app.ingestion.schemas import (
    LicenseMetadata,
    NormalizedCoordinates,
    NormalizedCountry,
    NormalizedCoverage,
    NormalizedEntityRef,
    NormalizedLatestReading,
    NormalizedLocation,
    NormalizedMeasurement,
    NormalizedSensorSummary,
    NormalizedSummary,
)

_MICROGRAM_ALIASES = {
    "µg/m³",
    "μg/m³",
    "µg/m3",
    "μg/m3",
    "ug/m³",
    "ug/m3",
    "ug/m^3",
    "micrograms per cubic meter",
}
_MILLIGRAM_ALIASES = {
    "mg/m³",
    "mg/m3",
    "mg/m^3",
    "milligrams per cubic meter",
}


def _attr(obj: Any, name: str, default: Any = None) -> Any:
    """Read attribute or dictionary key uniformly from SDK dataclasses or dicts."""
    if obj is None:
        return default
    if isinstance(obj, dict):
        return obj.get(name, default)
    return getattr(obj, name, default)


def parse_utc_datetime(raw: str | datetime | None) -> datetime | None:
    """Parse an ISO-8601 timestamp into timezone-aware UTC datetime, or None if absent/invalid."""
    if raw is None:
        return None
    if isinstance(raw, datetime):
        if raw.tzinfo is None:
            return raw.replace(tzinfo=UTC)
        return raw.astimezone(UTC)
    if not isinstance(raw, str):
        return None
    text = raw.strip()
    if not text:
        return None
    if text.endswith("Z"):
        text = f"{text[:-1]}+00:00"
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=UTC)
    return parsed.astimezone(UTC)


def normalize_unit_and_value(
    value: Any,
    raw_unit: str | None,
) -> tuple[float | None, float | None, str, str, str | None, bool, bool, list[str]]:
    """Normalize measurement value and unit while distinguishing missing vs. valid zero.

    Returns:
        `(raw_value, normalized_value, raw_unit_str, normalized_unit_str,
          conversion_note, is_missing, is_zero, quality_flags)`
    """
    unit_str = (raw_unit or "").strip() or "unknown"
    flags: list[str] = []

    numeric_value: float | None = None
    if value is None:
        flags.append("missing_value")
    elif isinstance(value, bool):
        flags.append("invalid_boolean_value")
    else:
        try:
            candidate = float(value)
            if math.isnan(candidate) or math.isinf(candidate):
                flags.append("non_finite_value")
            else:
                numeric_value = candidate
        except (TypeError, ValueError):
            flags.append("non_numeric_value")

    if numeric_value is None:
        normalized_unit = _canonical_unit_label(unit_str)
        return (None, None, unit_str, normalized_unit, None, True, False, flags)

    is_zero = numeric_value == 0.0
    lowered_unit = unit_str.lower()

    if lowered_unit in _MICROGRAM_ALIASES:
        return (
            numeric_value,
            numeric_value,
            unit_str,
            "µg/m³",
            None if unit_str == "µg/m³" else f"Standardized unit label '{unit_str}' to 'µg/m³'.",
            False,
            is_zero,
            flags,
        )

    if lowered_unit in _MILLIGRAM_ALIASES:
        return (
            numeric_value,
            numeric_value * 1000.0,
            unit_str,
            "µg/m³",
            f"Converted '{unit_str}' to 'µg/m³' using exact mass factor 1000.",
            False,
            is_zero,
            flags,
        )

    if lowered_unit in {"ppm", "ppb"}:
        return (
            numeric_value,
            numeric_value,
            unit_str,
            lowered_unit,
            "Preserved volumetric unit without assuming temperature/pressure for mass conversion.",
            False,
            is_zero,
            flags,
        )

    return (numeric_value, numeric_value, unit_str, unit_str, None, False, is_zero, flags)


def _canonical_unit_label(unit_str: str) -> str:
    lowered = unit_str.lower()
    if lowered in _MICROGRAM_ALIASES or lowered in _MILLIGRAM_ALIASES:
        return "µg/m³"
    if lowered in {"ppm", "ppb"}:
        return lowered
    return unit_str


def normalize_coordinates(raw: Any) -> NormalizedCoordinates | None:
    """Normalize coordinates dataclass/dict if valid."""
    if raw is None:
        return None
    lat = _attr(raw, "latitude")
    lon = _attr(raw, "longitude")
    if lat is None or lon is None:
        return None
    try:
        return NormalizedCoordinates(latitude=float(lat), longitude=float(lon))
    except (TypeError, ValueError):
        return None


def normalize_coverage(raw: Any) -> NormalizedCoverage | None:
    """Normalize OpenAQ Coverage object."""
    if raw is None:
        return None
    dt_from = _attr(raw, "datetime_from")
    dt_to = _attr(raw, "datetime_to")
    return NormalizedCoverage(
        expected_count=_attr(raw, "expected_count"),
        expected_interval=_attr(raw, "expected_interval"),
        observed_count=_attr(raw, "observed_count"),
        observed_interval=_attr(raw, "observed_interval"),
        percent_complete=_attr(raw, "percent_complete"),
        percent_coverage=_attr(raw, "percent_coverage"),
        datetime_from_utc=parse_utc_datetime(_attr(dt_from, "utc", dt_from)),
        datetime_to_utc=parse_utc_datetime(_attr(dt_to, "utc", dt_to)),
    )


def normalize_summary(raw: Any) -> NormalizedSummary | None:
    """Normalize OpenAQ Summary statistics object."""
    if raw is None:
        return None
    return NormalizedSummary(
        min=_attr(raw, "min"),
        q02=_attr(raw, "q02"),
        q25=_attr(raw, "q25"),
        median=_attr(raw, "median"),
        q75=_attr(raw, "q75"),
        q98=_attr(raw, "q98"),
        max=_attr(raw, "max"),
        sd=_attr(raw, "sd"),
        avg=_attr(raw, "avg"),
    )


def normalize_sensor(raw: Any) -> NormalizedSensorSummary:
    """Normalize OpenAQ Sensor or SensorBase object."""
    param = _attr(raw, "parameter")
    dt_first = _attr(raw, "datetime_first")
    dt_last = _attr(raw, "datetime_last")
    latest = _attr(raw, "latest")
    latest_dt = _attr(latest, "datetime")
    return NormalizedSensorSummary(
        id=int(_attr(raw, "id")),
        name=str(_attr(raw, "name", "")),
        parameter_id=_attr(param, "id"),
        parameter_name=str(_attr(param, "name", "unknown")),
        parameter_display_name=_attr(param, "display_name"),
        units=str(_attr(param, "units", "unknown")),
        datetime_first_utc=parse_utc_datetime(_attr(dt_first, "utc", dt_first)),
        datetime_last_utc=parse_utc_datetime(_attr(dt_last, "utc", dt_last)),
        coverage=normalize_coverage(_attr(raw, "coverage")),
        latest_value=_attr(latest, "value"),
        latest_datetime_utc=parse_utc_datetime(_attr(latest_dt, "utc", latest_dt)),
        summary=normalize_summary(_attr(raw, "summary")),
    )


def normalize_location(raw: Any, *, retrieved_at_utc: datetime) -> NormalizedLocation:
    """Normalize OpenAQ Location object and compute observation freshness."""
    country = _attr(raw, "country")
    owner = _attr(raw, "owner")
    provider = _attr(raw, "provider")
    dt_first = _attr(raw, "datetime_first")
    dt_last = _attr(raw, "datetime_last")
    last_utc = parse_utc_datetime(_attr(dt_last, "utc", dt_last))

    freshness_seconds: float | None = None
    if last_utc is not None:
        freshness_seconds = max(0.0, (retrieved_at_utc - last_utc).total_seconds())

    raw_bounds = _attr(raw, "bounds")
    bounds: tuple[float, float, float, float] | None = None
    if isinstance(raw_bounds, (list, tuple)) and len(raw_bounds) == 4:
        bounds = (
            float(raw_bounds[0]),
            float(raw_bounds[1]),
            float(raw_bounds[2]),
            float(raw_bounds[3]),
        )

    raw_licenses = _attr(raw, "licenses") or []
    license_ids: list[int] = []
    for item in raw_licenses:
        if isinstance(item, int):
            license_ids.append(item)
        else:
            lid = _attr(item, "id")
            if lid is not None:
                license_ids.append(int(lid))

    instruments_raw = _attr(raw, "instruments") or []
    sensors_raw = _attr(raw, "sensors") or []

    return NormalizedLocation(
        id=int(_attr(raw, "id")),
        name=str(_attr(raw, "name", "")),
        locality=_attr(raw, "locality"),
        timezone=_attr(raw, "timezone"),
        country=(
            NormalizedCountry(
                id=_attr(country, "id"),
                code=_attr(country, "code"),
                name=str(_attr(country, "name", "")),
            )
            if country is not None
            else None
        ),
        owner=(
            NormalizedEntityRef(id=_attr(owner, "id"), name=str(_attr(owner, "name", "")))
            if owner is not None
            else None
        ),
        provider=(
            NormalizedEntityRef(id=_attr(provider, "id"), name=str(_attr(provider, "name", "")))
            if provider is not None
            else None
        ),
        is_mobile=_attr(raw, "is_mobile"),
        is_monitor=_attr(raw, "is_monitor"),
        instruments=[
            NormalizedEntityRef(id=_attr(inst, "id"), name=str(_attr(inst, "name", "")))
            for inst in instruments_raw
        ],
        sensors=[normalize_sensor(sensor) for sensor in sensors_raw],
        coordinates=normalize_coordinates(_attr(raw, "coordinates")),
        bounds=bounds,
        distance_meters=_attr(raw, "distance"),
        datetime_first_utc=parse_utc_datetime(_attr(dt_first, "utc", dt_first)),
        datetime_last_utc=last_utc,
        freshness_seconds=freshness_seconds,
        license_ids=license_ids,
    )


def normalize_latest(raw: Any) -> NormalizedLatestReading:
    """Normalize an OpenAQ Latest reading, preserving valid zero vs. missing."""
    dt = _attr(raw, "datetime")
    raw_val = _attr(raw, "value")
    numeric_val, _, _, _, _, is_missing, is_zero, _ = normalize_unit_and_value(raw_val, None)
    return NormalizedLatestReading(
        locations_id=int(_attr(raw, "locations_id")),
        sensors_id=int(_attr(raw, "sensors_id")),
        datetime_utc=parse_utc_datetime(_attr(dt, "utc", dt)),
        datetime_local=_attr(dt, "local") if isinstance(dt, dict) or hasattr(dt, "local") else None,
        value=numeric_val,
        is_missing=is_missing,
        is_zero=is_zero,
        coordinates=normalize_coordinates(_attr(raw, "coordinates")),
    )


def normalize_measurement(raw: Any) -> NormalizedMeasurement:
    """Normalize an OpenAQ Measurement record to canonical UTC and unit-aware form."""
    period = _attr(raw, "period")
    dt_from = _attr(period, "datetime_from")
    dt_to = _attr(period, "datetime_to")
    param = _attr(raw, "parameter")

    from_utc = parse_utc_datetime(_attr(dt_from, "utc", dt_from))
    to_utc = parse_utc_datetime(_attr(dt_to, "utc", dt_to))

    raw_val = _attr(raw, "value")
    raw_unit = _attr(param, "units")
    (
        parsed_raw_val,
        norm_val,
        raw_unit_str,
        norm_unit_str,
        conversion_note,
        is_missing,
        is_zero,
        flags,
    ) = normalize_unit_and_value(raw_val, raw_unit)

    if from_utc is None or to_utc is None:
        flags.append("missing_or_invalid_timestamp")

    return NormalizedMeasurement(
        period_label=_attr(period, "label"),
        interval=_attr(period, "interval"),
        datetime_from_utc=from_utc,
        datetime_to_utc=to_utc,
        datetime_from_local=_attr(dt_from, "local"),
        datetime_to_local=_attr(dt_to, "local"),
        parameter_id=_attr(param, "id"),
        parameter_name=str(_attr(param, "name", "unknown")),
        parameter_display_name=_attr(param, "display_name"),
        raw_value=parsed_raw_val,
        raw_unit=raw_unit_str,
        normalized_value=norm_val,
        normalized_unit=norm_unit_str,
        unit_conversion_note=conversion_note,
        is_missing=is_missing,
        is_zero=is_zero,
        quality_flags=flags,
        coverage=normalize_coverage(_attr(raw, "coverage")),
        summary=normalize_summary(_attr(raw, "summary")),
    )


def normalize_license(raw: Any) -> LicenseMetadata:
    """Normalize an OpenAQ License resource."""
    return LicenseMetadata(
        id=int(_attr(raw, "id")),
        name=str(_attr(raw, "name", "")),
        commercial_use_allowed=_attr(raw, "commercial_use_allowed"),
        attribution_required=_attr(raw, "attribution_required"),
        share_alike_required=_attr(raw, "share_alike_required"),
        modification_allowed=_attr(raw, "modification_allowed"),
        redistribution_allowed=_attr(raw, "redistribution_allowed"),
        source_url=_attr(raw, "source_url"),
    )
