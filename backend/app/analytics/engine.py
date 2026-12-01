"""Historical time-series aggregation, trend, and period-over-period analytics."""

from __future__ import annotations

import math
from collections import Counter, defaultdict
from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Literal
from zoneinfo import ZoneInfo

import numpy as np
from scipy.stats import linregress

from app.analytics.schemas import (
    AggregatedBucket,
    AnalyticsConfig,
    DistributionStats,
    HistoricalAnalyticsReport,
    PeriodComparison,
    TrendSummary,
)
from app.ingestion.schemas import NormalizedMeasurement

_IST = ZoneInfo("Asia/Kolkata")


def _as_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def _tz(name: Literal["UTC", "Asia/Kolkata"]) -> ZoneInfo | UTC:
    return _IST if name == "Asia/Kolkata" else UTC


def _bucket_start_and_label(
    dt_utc: datetime,
    *,
    granularity: Literal["hourly", "daily", "monthly"],
    display_timezone: Literal["UTC", "Asia/Kolkata"],
) -> tuple[datetime, str, str]:
    """Compute canonical bucket start (UTC + display TZ) respecting requested display TZ."""
    tz = _tz(display_timezone)
    local_dt = dt_utc.astimezone(tz)
    if granularity == "hourly":
        local_start = local_dt.replace(minute=0, second=0, microsecond=0)
        label = local_start.strftime("%Y-%m-%d %H:00")
    elif granularity == "daily":
        local_start = local_dt.replace(hour=0, minute=0, second=0, microsecond=0)
        label = local_start.strftime("%Y-%m-%d")
    else:
        local_start = local_dt.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        label = local_start.strftime("%Y-%m")
    return local_start.astimezone(UTC), local_start.isoformat(), label


def _distribution_from_values(
    values: list[float],
    *,
    missing_count: int,
    valid_zero_count: int,
) -> DistributionStats:
    if not values:
        return DistributionStats(
            count=0,
            missing_count=missing_count,
            valid_zero_count=0,
        )
    arr = np.array(values, dtype=float)
    std = float(np.std(arr, ddof=1)) if len(arr) > 1 else 0.0
    return DistributionStats(
        count=len(values),
        missing_count=missing_count,
        valid_zero_count=valid_zero_count,
        min=round(float(np.min(arr)), 4),
        max=round(float(np.max(arr)), 4),
        mean=round(float(np.mean(arr)), 4),
        median=round(float(np.median(arr)), 4),
        std=round(std, 4),
        p10=round(float(np.percentile(arr, 10)), 4),
        p25=round(float(np.percentile(arr, 25)), 4),
        p75=round(float(np.percentile(arr, 75)), 4),
        p90=round(float(np.percentile(arr, 90)), 4),
        p95=round(float(np.percentile(arr, 95)), 4),
    )


def analyze_history(
    records: Sequence[NormalizedMeasurement],
    *,
    sensor_id: int | None = None,
    config: AnalyticsConfig | None = None,
    reference_time_utc: datetime | None = None,
) -> HistoricalAnalyticsReport:
    """Compute hourly/daily/monthly analytics, trends, and period comparisons."""
    cfg = config or AnalyticsConfig()
    ref_now = _as_utc(reference_time_utc) or datetime.now(UTC)

    if not records:
        return HistoricalAnalyticsReport(
            sensor_id=sensor_id,
            granularity=cfg.granularity,
            display_timezone=cfg.display_timezone,
            coverage_percentage=0.0,
            distribution=DistributionStats(count=0, missing_count=0, valid_zero_count=0),
            series=[],
            trend=TrendSummary(
                direction="insufficient_data",
                note="No measurement records available for trend estimation.",
            ),
            period_comparison=PeriodComparison(
                status="insufficient_data",
                note="No measurement records available for period comparison.",
            ),
        )

    param_counts = Counter(r.parameter_name for r in records if r.parameter_name)
    dominant_param = param_counts.most_common(1)[0][0] if param_counts else None
    unit_counts = Counter(r.normalized_unit for r in records if r.normalized_unit)
    dominant_unit = unit_counts.most_common(1)[0][0] if unit_counts else None

    valid_points: list[tuple[datetime, float, bool]] = []
    buckets: dict[tuple[datetime, str, str], dict[str, list[float] | int]] = defaultdict(
        lambda: {"values": [], "missing": 0, "zeros": 0}
    )
    missing_total = 0

    for rec in records:
        dt_utc = _as_utc(rec.datetime_from_utc)
        if dt_utc is None or "missing_or_invalid_timestamp" in rec.quality_flags:
            missing_total += 1
            continue

        bucket_key = _bucket_start_and_label(
            dt_utc,
            granularity=cfg.granularity,
            display_timezone=cfg.display_timezone,
        )
        val = rec.normalized_value
        if rec.is_missing or val is None or not math.isfinite(val):
            missing_total += 1
            buckets[bucket_key]["missing"] = int(buckets[bucket_key]["missing"]) + 1
            continue

        val_f = float(val)
        valid_points.append((dt_utc, val_f, rec.is_zero))
        cast_vals = buckets[bucket_key]["values"]
        assert isinstance(cast_vals, list)
        cast_vals.append(val_f)
        if rec.is_zero:
            buckets[bucket_key]["zeros"] = int(buckets[bucket_key]["zeros"]) + 1

    valid_points.sort(key=lambda item: item[0])
    all_valid_values = [val for _, val, _ in valid_points]
    valid_zero_total = sum(1 for _, _, is_z in valid_points if is_z)
    distribution = _distribution_from_values(
        all_valid_values,
        missing_count=missing_total,
        valid_zero_count=valid_zero_total,
    )

    series: list[AggregatedBucket] = []
    for (b_utc, b_disp, b_label), agg in sorted(buckets.items(), key=lambda item: item[0][0]):
        vals = agg["values"]
        assert isinstance(vals, list)
        b_missing = int(agg["missing"])
        b_zeros = int(agg["zeros"])
        if vals:
            arr = np.array(vals, dtype=float)
            b_std = float(np.std(arr, ddof=1)) if len(arr) > 1 else 0.0
            series.append(
                AggregatedBucket(
                    bucket_start_utc=b_utc,
                    bucket_start_display=b_disp,
                    bucket_label=b_label,
                    count=len(vals),
                    missing_count=b_missing,
                    valid_zero_count=b_zeros,
                    min=round(float(np.min(arr)), 4),
                    max=round(float(np.max(arr)), 4),
                    mean=round(float(np.mean(arr)), 4),
                    median=round(float(np.median(arr)), 4),
                    std=round(b_std, 4),
                )
            )
        else:
            series.append(
                AggregatedBucket(
                    bucket_start_utc=b_utc,
                    bucket_start_display=b_disp,
                    bucket_label=b_label,
                    count=0,
                    missing_count=b_missing,
                    valid_zero_count=0,
                )
            )

    observed_first = valid_points[0][0] if valid_points else None
    observed_last = valid_points[-1][0] if valid_points else None
    tz = _tz(cfg.display_timezone)
    observed_first_disp = observed_first.astimezone(tz).isoformat() if observed_first else None
    observed_last_disp = observed_last.astimezone(tz).isoformat() if observed_last else None

    freshness_seconds: float | None = None
    is_stale: bool | None = None
    if observed_last is not None:
        freshness_seconds = round(max(0.0, (ref_now - observed_last).total_seconds()), 2)
        is_stale = freshness_seconds > (cfg.stale_after_hours * 3600.0)

    total_evaluated = len(valid_points) + missing_total
    coverage_pct = (
        round((len(valid_points) / total_evaluated) * 100.0, 2) if total_evaluated > 0 else 0.0
    )

    # Trend across valid aggregated buckets
    valid_buckets = [b for b in series if b.mean is not None and b.count > 0]
    if len(valid_buckets) < 3:
        trend = TrendSummary(
            direction="insufficient_data",
            buckets_evaluated=len(valid_buckets),
            note="At least 3 non-empty time buckets are required to compute a linear trend.",
        )
    else:
        t0 = valid_buckets[0].bucket_start_utc
        xs = np.array(
            [(b.bucket_start_utc - t0).total_seconds() / 86400.0 for b in valid_buckets],
            dtype=float,
        )
        ys = np.array([float(b.mean) for b in valid_buckets], dtype=float)
        if np.ptp(xs) <= 0.0 or np.ptp(ys) <= 1e-12:
            trend = TrendSummary(
                direction="stable",
                slope_per_day=0.0,
                r_squared=0.0,
                buckets_evaluated=len(valid_buckets),
                note="Bucket means are constant across evaluated buckets.",
            )
        else:
            reg = linregress(xs, ys)
            slope = float(reg.slope)
            r_sq = float(reg.rvalue**2)
            # Treat near-zero slope relative to mean magnitude as stable
            mean_mag = max(1.0, float(np.mean(np.abs(ys))))
            if abs(slope) < 1e-4 * mean_mag:
                direction: Literal["increasing", "decreasing", "stable"] = "stable"
            elif slope > 0:
                direction = "increasing"
            else:
                direction = "decreasing"
            trend = TrendSummary(
                direction=direction,
                slope_per_day=round(slope, 4),
                r_squared=round(r_sq, 4),
                buckets_evaluated=len(valid_buckets),
                note=(
                    f"OLS slope across {len(valid_buckets)} {cfg.granularity} bucket means "
                    f"({cfg.display_timezone} alignment)."
                ),
            )

    # Period-over-period comparison (chronological first half vs. second half)
    if len(valid_points) < 2:
        comparison = PeriodComparison(
            status="insufficient_data",
            note="At least 2 valid observations are required for period-over-period comparison.",
        )
    else:
        mid = len(valid_points) // 2
        first_half = valid_points[:mid]
        second_half = valid_points[mid:]
        b_mean = float(np.mean([v for _, v, _ in first_half]))
        r_mean = float(np.mean([v for _, v, _ in second_half]))
        delta = r_mean - b_mean
        pct = round((delta / b_mean) * 100.0, 2) if abs(b_mean) > 1e-12 else None
        comparison = PeriodComparison(
            status="completed",
            baseline_label=(
                f"{first_half[0][0].astimezone(tz).date().isoformat()} to "
                f"{first_half[-1][0].astimezone(tz).date().isoformat()}"
            ),
            recent_label=(
                f"{second_half[0][0].astimezone(tz).date().isoformat()} to "
                f"{second_half[-1][0].astimezone(tz).date().isoformat()}"
            ),
            baseline_count=len(first_half),
            recent_count=len(second_half),
            baseline_mean=round(b_mean, 4),
            recent_mean=round(r_mean, 4),
            absolute_delta=round(delta, 4),
            percent_change=pct,
            note="Chronological split comparison between earlier half and recent half.",
        )

    return HistoricalAnalyticsReport(
        sensor_id=sensor_id,
        parameter_name=dominant_param,
        unit=dominant_unit,
        granularity=cfg.granularity,
        display_timezone=cfg.display_timezone,
        observed_first_utc=observed_first,
        observed_last_utc=observed_last,
        observed_first_display=observed_first_disp,
        observed_last_display=observed_last_disp,
        freshness_seconds=freshness_seconds,
        is_stale=is_stale,
        coverage_percentage=coverage_pct,
        distribution=distribution,
        series=series,
        trend=trend,
        period_comparison=comparison,
    )
