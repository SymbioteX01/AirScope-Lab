"""Unit tests for the Data Quality Auditor."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from app.ingestion.schemas import NormalizedMeasurement
from app.quality.auditor import audit_measurements
from app.quality.schemas import QualityConfig, QualityWeights
from pydantic import ValidationError


def _meas(
    dt: datetime | None,
    value: float | None,
    *,
    param: str = "pm25",
    raw_unit: str = "µg/m³",
    norm_unit: str = "µg/m³",
    flags: list[str] | None = None,
) -> NormalizedMeasurement:
    is_missing = value is None
    is_zero = value == 0.0 if value is not None else False
    return NormalizedMeasurement(
        period_label="1hour",
        interval="01:00:00",
        datetime_from_utc=dt,
        datetime_to_utc=(dt + timedelta(hours=1)) if dt else None,
        parameter_name=param,
        raw_value=value,
        raw_unit=raw_unit,
        normalized_value=value,
        normalized_unit=norm_unit,
        is_missing=is_missing,
        is_zero=is_zero,
        quality_flags=flags or [],
    )


def test_quality_auditor_preserves_valid_zeros_and_scores_clean_series_high() -> None:
    base = datetime(2026, 11, 1, 0, 0, tzinfo=UTC)
    records = [_meas(base + timedelta(hours=i), 0.0 if i == 2 else 20.0 + i) for i in range(10)]
    report = audit_measurements(
        records,
        sensor_id=501,
        reference_time_utc=base + timedelta(hours=11),
    )
    assert report.overall_score >= 95.0
    assert report.quality_grade == "excellent"
    assert report.counts.valid_records_count == 10
    assert report.counts.valid_zero_count == 1
    assert report.counts.missing_expected_buckets_count == 0
    assert report.counts.missing_value_percentage == 0.0
    assert any(issue.code == "valid_zeros_preserved" for issue in report.issues)


def test_quality_auditor_detects_missing_gaps_duplicates_and_invalid_values() -> None:
    base = datetime(2026, 11, 1, 0, 0, tzinfo=UTC)
    records = [
        _meas(base, 30.0),
        _meas(base, 30.0),  # exact duplicate
        _meas(base + timedelta(hours=1), 40.0),
        _meas(base + timedelta(hours=1), 45.0),  # conflicting duplicate
        _meas(base + timedelta(hours=2), None),  # explicit missing value
        # hours 3 and 4 absent -> 3h gap from hour 1 to hour 5
        _meas(base + timedelta(hours=5), -5.0),  # negative concentration
        _meas(base + timedelta(hours=6), 3500.0),  # above operational pm25 bound (2000)
        _meas(None, 22.0, flags=["missing_or_invalid_timestamp"]),  # invalid timestamp
        _meas(base + timedelta(hours=7), 15.0, norm_unit="ppm", raw_unit="ppm"),  # unit mismatch
    ]
    report = audit_measurements(
        records,
        sensor_id=501,
        config=QualityConfig(expected_interval_seconds=3600.0),
        reference_time_utc=base + timedelta(hours=8),
    )
    assert report.counts.duplicate_exact_count == 1
    assert report.counts.duplicate_conflicting_count == 1
    assert report.counts.invalid_timestamp_count == 1
    assert report.counts.negative_value_count == 1
    assert report.counts.suspicious_extreme_count == 1
    assert report.counts.inconsistent_unit_count == 1
    assert report.counts.missing_value_records_count == 1
    assert report.total_gaps_count >= 1
    assert report.gaps[0].duration_seconds == 4 * 3600.0
    assert report.overall_score < 85.0


def test_quality_auditor_allows_negative_temperature_and_flags_zero_flatlines() -> None:
    base = datetime(2026, 11, 1, 0, 0, tzinfo=UTC)
    temp_records = [
        _meas(
            base + timedelta(hours=i), -2.5 + i, param="temperature", raw_unit="°C", norm_unit="°C"
        )
        for i in range(6)
    ]
    temp_report = audit_measurements(temp_records, reference_time_utc=base + timedelta(hours=6))
    assert temp_report.counts.negative_value_count == 0

    zero_flatline = [_meas(base + timedelta(hours=i), 0.0) for i in range(8)]
    zero_report = audit_measurements(zero_flatline, reference_time_utc=base + timedelta(hours=9))
    assert zero_report.counts.valid_zero_count == 8
    assert zero_report.counts.missing_value_percentage == 0.0
    assert zero_report.counts.flatline_zero_runs_count == 1
    assert any(i.code == "prolonged_zero_flatline" for i in zero_report.issues)


def test_quality_auditor_handles_empty_and_all_missing_datasets() -> None:
    empty_report = audit_measurements([])
    assert empty_report.overall_score == 0.0
    assert empty_report.quality_grade == "insufficient_data"

    base = datetime(2026, 11, 1, 0, 0, tzinfo=UTC)
    all_missing = [_meas(base + timedelta(hours=i), None) for i in range(4)]
    missing_report = audit_measurements(all_missing, reference_time_utc=base + timedelta(hours=5))
    assert missing_report.overall_score == 0.0
    assert missing_report.quality_grade == "insufficient_data"
    assert missing_report.counts.missing_value_percentage == 100.0


def test_quality_weights_must_sum_to_one() -> None:
    with pytest.raises(ValidationError, match=r"sum to 1\.0"):
        QualityWeights(completeness=0.5, temporal_regularity=0.5, uniqueness=0.5)
