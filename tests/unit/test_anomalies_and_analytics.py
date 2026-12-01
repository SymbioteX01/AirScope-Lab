"""Unit tests for Anomaly Detection Engine and Historical Analytics."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from app.analytics.engine import analyze_history
from app.analytics.schemas import AnalyticsConfig
from app.anomalies.detector import detect_anomalies
from app.anomalies.schemas import AnomalyConfig
from app.ingestion.schemas import NormalizedMeasurement


def _meas(
    dt: datetime | None,
    value: float | None,
    *,
    raw_value: float | None = None,
    raw_unit: str = "µg/m³",
    norm_unit: str = "µg/m³",
) -> NormalizedMeasurement:
    return NormalizedMeasurement(
        period_label="1hour",
        interval="01:00:00",
        datetime_from_utc=dt,
        datetime_to_utc=(dt + timedelta(hours=1)) if dt else None,
        parameter_name="pm25",
        raw_value=raw_value if raw_value is not None else value,
        raw_unit=raw_unit,
        normalized_value=value,
        normalized_unit=norm_unit,
        is_missing=value is None,
        is_zero=(value == 0.0) if value is not None else False,
        quality_flags=[],
    )


def test_anomaly_detector_flags_spike_across_methods_with_ist_display() -> None:
    base = datetime(2026, 11, 1, 0, 0, tzinfo=UTC)
    records = [_meas(base + timedelta(hours=i), 30.0 + (i % 3)) for i in range(25)]
    # Inject a pronounced spike with mg/m3 raw representation
    records[15] = _meas(
        base + timedelta(hours=15),
        450.0,
        raw_value=0.45,
        raw_unit="mg/m3",
        norm_unit="µg/m³",
    )
    report = detect_anomalies(
        records,
        sensor_id=501,
        config=AnomalyConfig(display_timezone="Asia/Kolkata", min_samples=10),
    )
    assert report.valid_samples_evaluated == 25
    assert all(s.status == "completed" for s in report.method_summaries)
    methods_flagged = {a.method for a in report.anomalies}
    assert methods_flagged == {"iqr", "zscore", "modified_zscore", "rolling"}
    sample = report.anomalies[0]
    assert sample.original_value == 0.45
    assert sample.raw_unit == "mg/m3"
    assert sample.normalized_value == 450.0
    assert sample.classification == "statistical_flag_requires_investigation"
    assert sample.timestamp_display.endswith("+05:30")
    assert "not automatically indicate sensor malfunction" in report.disclaimer.lower()


def test_anomaly_detector_handles_constant_empty_and_sparse_series_safely() -> None:
    empty_report = detect_anomalies([])
    assert empty_report.valid_samples_evaluated == 0
    assert all(s.status == "skipped_insufficient_samples" for s in empty_report.method_summaries)

    base = datetime(2026, 11, 1, 0, 0, tzinfo=UTC)
    sparse = [_meas(base + timedelta(hours=i), 25.0 + i) for i in range(5)]
    sparse_report = detect_anomalies(sparse, config=AnomalyConfig(min_samples=10))
    assert sparse_report.anomalies == []
    assert all(s.status == "skipped_insufficient_samples" for s in sparse_report.method_summaries)

    constant = [_meas(base + timedelta(hours=i), 42.0) for i in range(15)]
    constant_report = detect_anomalies(constant, config=AnomalyConfig(min_samples=10))
    assert constant_report.anomalies == []
    assert all(s.status == "skipped_zero_dispersion" for s in constant_report.method_summaries)


def test_anomaly_detector_handles_skewed_series_with_modified_zscore() -> None:
    base = datetime(2026, 11, 1, 0, 0, tzinfo=UTC)
    # Mostly ~10-14 with one massive 900 spike that inflates classical SD
    values = [10.0, 11.0, 12.0, 13.0, 11.5, 12.5, 10.5, 13.5, 11.0, 12.0, 10.0, 14.0, 900.0]
    records = [_meas(base + timedelta(hours=i), v) for i, v in enumerate(values)]
    report = detect_anomalies(
        records,
        config=AnomalyConfig(methods=["modified_zscore"], min_samples=10),
    )
    assert len(report.anomalies) == 1
    assert report.anomalies[0].normalized_value == 900.0
    assert report.anomalies[0].direction == "high"


def test_historical_analytics_utc_vs_ist_bucketing_trend_and_comparison() -> None:
    # 2026-11-01 19:00 UTC is 2026-11-02 00:30 IST (crosses midnight in IST!)
    records = [
        _meas(datetime(2026, 11, 1, 10, 0, tzinfo=UTC), 20.0),
        _meas(datetime(2026, 11, 1, 19, 0, tzinfo=UTC), 40.0),
        _meas(datetime(2026, 11, 2, 10, 0, tzinfo=UTC), 60.0),
        _meas(datetime(2026, 11, 3, 10, 0, tzinfo=UTC), 80.0),
        _meas(datetime(2026, 11, 3, 11, 0, tzinfo=UTC), None),  # missing record
        _meas(datetime(2026, 11, 4, 10, 0, tzinfo=UTC), 0.0),  # valid zero
    ]

    utc_report = analyze_history(
        records,
        sensor_id=501,
        config=AnalyticsConfig(granularity="daily", display_timezone="UTC"),
        reference_time_utc=datetime(2026, 11, 4, 12, 0, tzinfo=UTC),
    )
    utc_labels = [b.bucket_label for b in utc_report.series]
    assert utc_labels == ["2026-11-01", "2026-11-02", "2026-11-03", "2026-11-04"]
    assert utc_report.series[0].count == 2  # both 10:00 UTC and 19:00 UTC fall on Nov 1 UTC
    assert utc_report.distribution.valid_zero_count == 1
    assert utc_report.distribution.missing_count == 1
    assert utc_report.is_stale is False

    ist_report = analyze_history(
        records,
        sensor_id=501,
        config=AnalyticsConfig(granularity="daily", display_timezone="Asia/Kolkata"),
        reference_time_utc=datetime(2026, 11, 4, 12, 0, tzinfo=UTC),
    )
    assert ist_report.series[0].count == 1  # only 15:30 IST on Nov 1 IST
    assert ist_report.series[1].count == 2  # 00:30 IST + 15:30 IST both on Nov 2 IST!

    # Monthly and hourly granularities + trend/comparison checks
    increasing_records = [
        _meas(datetime(2026, 11, 1, 0, 0, tzinfo=UTC) + timedelta(days=i), 10.0 + i * 5.0)
        for i in range(6)
    ]
    trend_report = analyze_history(
        increasing_records,
        config=AnalyticsConfig(granularity="daily", display_timezone="UTC"),
    )
    assert trend_report.trend.direction == "increasing"
    assert trend_report.trend.slope_per_day == 5.0
    assert trend_report.period_comparison.status == "completed"
    assert trend_report.period_comparison.absolute_delta == 15.0

    monthly_report = analyze_history(
        increasing_records,
        config=AnalyticsConfig(granularity="monthly", display_timezone="UTC"),
    )
    assert len(monthly_report.series) == 1
    assert monthly_report.series[0].bucket_label == "2026-11"
    assert monthly_report.trend.direction == "insufficient_data"


def test_historical_analytics_handles_empty_and_zero_baseline_comparison() -> None:
    empty = analyze_history([])
    assert empty.coverage_percentage == 0.0
    assert empty.trend.direction == "insufficient_data"
    assert empty.period_comparison.status == "insufficient_data"

    base = datetime(2026, 11, 1, 0, 0, tzinfo=UTC)
    zero_baseline = [
        _meas(base, 0.0),
        _meas(base + timedelta(hours=1), 0.0),
        _meas(base + timedelta(hours=2), 10.0),
        _meas(base + timedelta(hours=3), 10.0),
    ]
    rep = analyze_history(zero_baseline, config=AnalyticsConfig(granularity="hourly"))
    assert rep.period_comparison.baseline_mean == 0.0
    assert rep.period_comparison.absolute_delta == 10.0
    assert rep.period_comparison.percent_change is None
