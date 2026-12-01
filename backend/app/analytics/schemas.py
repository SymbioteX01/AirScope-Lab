"""Pydantic schemas for AirScope Lab Historical Analytics."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class AnalyticsConfig(BaseModel):
    """Configuration for historical time-series aggregation and comparison."""

    granularity: Literal["hourly", "daily", "monthly"] = "daily"
    display_timezone: Literal["UTC", "Asia/Kolkata"] = "UTC"
    stale_after_hours: float = Field(default=24.0, gt=0.0, le=8760.0)


class DistributionStats(BaseModel):
    """Descriptive statistics over valid finite measurements."""

    count: int
    missing_count: int
    valid_zero_count: int
    min: float | None = None
    max: float | None = None
    mean: float | None = None
    median: float | None = None
    std: float | None = None
    p10: float | None = None
    p25: float | None = None
    p75: float | None = None
    p90: float | None = None
    p95: float | None = None


class AggregatedBucket(BaseModel):
    """Time-bucket summary preserving UTC start and display-timezone label."""

    bucket_start_utc: datetime
    bucket_start_display: str
    bucket_label: str
    count: int
    missing_count: int
    valid_zero_count: int
    min: float | None = None
    max: float | None = None
    mean: float | None = None
    median: float | None = None
    std: float | None = None


class TrendSummary(BaseModel):
    """Ordinary least-squares trend across aggregated bucket means."""

    direction: Literal["increasing", "decreasing", "stable", "insufficient_data"]
    slope_per_day: float | None = None
    r_squared: float | None = None
    buckets_evaluated: int = 0
    note: str


class PeriodComparison(BaseModel):
    """Comparison between first half and second half of observed chronological records."""

    status: Literal["completed", "insufficient_data"]
    baseline_label: str | None = None
    recent_label: str | None = None
    baseline_count: int = 0
    recent_count: int = 0
    baseline_mean: float | None = None
    recent_mean: float | None = None
    absolute_delta: float | None = None
    percent_change: float | None = None
    note: str


class HistoricalAnalyticsReport(BaseModel):
    """Complete historical analytics output for a sensor time series."""

    sensor_id: int | None = None
    parameter_name: str | None = None
    unit: str | None = None
    granularity: Literal["hourly", "daily", "monthly"]
    display_timezone: Literal["UTC", "Asia/Kolkata"]
    observed_first_utc: datetime | None = None
    observed_last_utc: datetime | None = None
    observed_first_display: str | None = None
    observed_last_display: str | None = None
    freshness_seconds: float | None = None
    is_stale: bool | None = None
    coverage_percentage: float = Field(ge=0.0, le=100.0)
    distribution: DistributionStats
    series: list[AggregatedBucket] = Field(default_factory=list)
    trend: TrendSummary
    period_comparison: PeriodComparison
