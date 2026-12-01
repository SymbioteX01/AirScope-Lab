"""Unit tests for timestamp normalization, unit preservation, and zero vs. missing."""

from __future__ import annotations

import math
from datetime import UTC, datetime

from app.ingestion.normalization import (
    normalize_latest,
    normalize_location,
    normalize_measurement,
    normalize_unit_and_value,
    parse_utc_datetime,
)


def test_parse_utc_datetime_converts_ist_offset_to_utc() -> None:
    parsed = parse_utc_datetime("2026-11-01T12:30:00+05:30")
    assert parsed is not None
    assert parsed.tzinfo == UTC
    assert parsed == datetime(2026, 11, 1, 7, 0, 0, tzinfo=UTC)


def test_parse_utc_datetime_handles_z_and_invalid_strings() -> None:
    assert parse_utc_datetime("2026-11-01T07:00:00Z") == datetime(2026, 11, 1, 7, 0, 0, tzinfo=UTC)
    assert parse_utc_datetime("not-a-timestamp") is None
    assert parse_utc_datetime(None) is None


def test_zero_measurement_is_not_treated_as_missing() -> None:
    raw_val, norm_val, raw_u, norm_u, _, is_missing, is_zero, flags = normalize_unit_and_value(
        0.0, "µg/m³"
    )
    assert raw_val == 0.0
    assert norm_val == 0.0
    assert raw_u == "µg/m³"
    assert norm_u == "µg/m³"
    assert is_missing is False
    assert is_zero is True
    assert flags == []


def test_missing_and_nan_values_are_not_converted_to_zero() -> None:
    for bad in (None, float("nan"), float("inf")):
        raw_val, norm_val, _, _, _, is_missing, is_zero, flags = normalize_unit_and_value(
            bad, "ug/m3"
        )
        assert raw_val is None
        assert norm_val is None
        assert is_missing is True
        assert is_zero is False
        assert flags


def test_unit_conversion_mg_to_ug_and_ppm_preservation() -> None:
    raw_val, norm_val, raw_u, norm_u, note, _, _, _ = normalize_unit_and_value(1.25, "mg/m3")
    assert raw_val == 1.25
    assert norm_val == 1250.0
    assert raw_u == "mg/m3"
    assert norm_u == "µg/m³"
    assert note is not None and "1000" in note

    raw_ppm, norm_ppm, raw_u_ppm, norm_u_ppm, ppm_note, _, _, _ = normalize_unit_and_value(
        0.42, "ppm"
    )
    assert raw_ppm == 0.42
    assert norm_ppm == 0.42
    assert raw_u_ppm == "ppm"
    assert norm_u_ppm == "ppm"
    assert ppm_note is not None and "temperature/pressure" in ppm_note


def test_normalize_measurement_flags_invalid_timestamp_and_preserves_local() -> None:
    raw_record = {
        "period": {
            "label": "1hour",
            "interval": "01:00:00",
            "datetime_from": {"utc": "bad-ts", "local": "2026-11-01T12:00:00+05:30"},
            "datetime_to": {"utc": "2026-11-01T07:30:00Z", "local": "2026-11-01T13:00:00+05:30"},
        },
        "value": 0.0,
        "parameter": {"id": 2, "name": "pm25", "units": "ug/m3", "display_name": "PM2.5"},
        "coverage": None,
        "summary": None,
    }
    norm = normalize_measurement(raw_record)
    assert norm.is_zero is True
    assert norm.is_missing is False
    assert norm.normalized_unit == "µg/m³"
    assert norm.raw_unit == "ug/m3"
    assert norm.datetime_from_local == "2026-11-01T12:00:00+05:30"
    assert "missing_or_invalid_timestamp" in norm.quality_flags


def test_normalize_location_and_latest_compute_freshness_and_zero_distinction() -> None:
    retrieved = datetime(2026, 11, 1, 10, 0, 0, tzinfo=UTC)
    loc = normalize_location(
        {
            "id": 8118,
            "name": "Shivajinagar, Pune - MPCB",
            "locality": "Pune",
            "timezone": "Asia/Kolkata",
            "country": {"id": 9, "code": "IN", "name": "India"},
            "owner": {"id": 1, "name": "MPCB"},
            "provider": {"id": 2, "name": "CPCB"},
            "is_mobile": False,
            "is_monitor": True,
            "instruments": [{"id": 10, "name": "BAM"}],
            "sensors": [
                {
                    "id": 501,
                    "name": "pm25 µg/m³",
                    "parameter": {"id": 2, "name": "pm25", "units": "µg/m³"},
                }
            ],
            "coordinates": {"latitude": 18.5308, "longitude": 73.8475},
            "bounds": [73.8, 18.5, 73.9, 18.6],
            "distance": 1200.0,
            "datetime_first": {"utc": "2020-01-01T00:00:00Z", "local": "2020-01-01T05:30:00+05:30"},
            "datetime_last": {"utc": "2026-11-01T09:00:00Z", "local": "2026-11-01T14:30:00+05:30"},
            "licenses": [33],
        },
        retrieved_at_utc=retrieved,
    )
    assert loc.freshness_seconds == 3600.0
    assert loc.license_ids == [33]
    assert loc.sensors[0].parameter_name == "pm25"

    latest_zero = normalize_latest(
        {
            "locations_id": 8118,
            "sensors_id": 501,
            "datetime": {"utc": "2026-11-01T09:00:00Z", "local": "2026-11-01T14:30:00+05:30"},
            "value": 0.0,
            "coordinates": {"latitude": 18.5308, "longitude": 73.8475},
        }
    )
    latest_missing = normalize_latest(
        {
            "locations_id": 8118,
            "sensors_id": 502,
            "datetime": {"utc": "2026-11-01T09:00:00Z", "local": "2026-11-01T14:30:00+05:30"},
            "value": math.nan,
            "coordinates": None,
        }
    )
    assert latest_zero.is_zero is True and latest_zero.is_missing is False
    assert latest_missing.is_missing is True and latest_missing.value is None
