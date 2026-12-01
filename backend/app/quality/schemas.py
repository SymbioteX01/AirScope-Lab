"""Pydantic schemas for AirScope Lab Data Quality Auditor."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, model_validator

DEFAULT_PLAUSIBLE_UPPER_BOUNDS: dict[str, float] = {
    "pm25": 2000.0,
    "pm10": 5000.0,
    "no2": 5000.0,
    "no": 5000.0,
    "nox": 5000.0,
    "so2": 5000.0,
    "o3": 2000.0,
    "co": 100000.0,
    "bc": 1000.0,
}


class QualityWeights(BaseModel):
    """Configurable sub-score weights summing to 1.0."""

    completeness: float = Field(default=0.35, ge=0.0, le=1.0)
    temporal_regularity: float = Field(default=0.20, ge=0.0, le=1.0)
    uniqueness: float = Field(default=0.15, ge=0.0, le=1.0)
    validity: float = Field(default=0.20, ge=0.0, le=1.0)
    consistency_freshness: float = Field(default=0.10, ge=0.0, le=1.0)

    @model_validator(mode="after")
    def _check_sum(self) -> QualityWeights:
        total = (
            self.completeness
            + self.temporal_regularity
            + self.uniqueness
            + self.validity
            + self.consistency_freshness
        )
        if abs(total - 1.0) > 1e-6:
            raise ValueError(f"QualityWeights must sum to 1.0 (got {total:.4f}).")
        return self


class QualityConfig(BaseModel):
    """Configurable thresholds for the Data Quality Auditor."""

    expected_interval_seconds: float | None = Field(default=None, gt=0.0, le=86400.0 * 366)
    gap_multiplier: float = Field(default=1.5, gt=1.0, le=10.0)
    stale_after_hours: float = Field(default=24.0, gt=0.0, le=8760.0)
    future_skew_tolerance_seconds: float = Field(default=300.0, ge=0.0, le=86400.0)
    flatline_zero_run_threshold: int = Field(default=6, ge=2, le=500)
    allow_negative_values: bool = False
    plausible_upper_bounds: dict[str, float] = Field(
        default_factory=lambda: dict(DEFAULT_PLAUSIBLE_UPPER_BOUNDS)
    )
    weights: QualityWeights = Field(default_factory=QualityWeights)


class MetricScore(BaseModel):
    """Individual data-quality dimension score and weight breakdown."""

    name: str
    score: float = Field(ge=0.0, le=100.0)
    weight: float = Field(ge=0.0, le=1.0)
    weighted_contribution: float = Field(ge=0.0, le=100.0)
    explanation: str


class GapInterval(BaseModel):
    """Detected sampling gap between consecutive valid timestamps."""

    start_utc: datetime
    end_utc: datetime
    duration_seconds: float
    missing_intervals_estimated: int


class QualityIssue(BaseModel):
    """Actionable data-quality finding with sample timestamps."""

    code: str
    severity: Literal["info", "warning", "critical"]
    count: int
    message: str
    sample_timestamps_utc: list[datetime] = Field(default_factory=list)


class QualityCounts(BaseModel):
    """Detailed counts separating valid zeros, missing intervals, duplicates, and invalid values."""

    total_records_received: int
    valid_records_count: int
    valid_zero_count: int
    missing_value_records_count: int
    missing_expected_buckets_count: int
    effective_expected_count: int
    missing_value_percentage: float = Field(ge=0.0, le=100.0)
    duplicate_exact_count: int
    duplicate_conflicting_count: int
    invalid_timestamp_count: int
    negative_value_count: int
    suspicious_extreme_count: int
    inconsistent_unit_count: int
    flatline_zero_runs_count: int


class TemporalCoverageSummary(BaseModel):
    """Temporal coverage, sampling cadence, and data freshness metrics."""

    observed_first_utc: datetime | None = None
    observed_last_utc: datetime | None = None
    expected_interval_seconds: float | None = None
    interval_source: Literal["configured", "inferred_median", "unavailable"] = "unavailable"
    observed_interval_median_seconds: float | None = None
    observed_interval_p10_seconds: float | None = None
    observed_interval_p90_seconds: float | None = None
    temporal_coverage_percentage: float = Field(ge=0.0, le=100.0)
    freshness_seconds: float | None = None
    is_stale: bool | None = None


class QualityAuditReport(BaseModel):
    """Complete explainable Data Quality Audit output."""

    sensor_id: int | None = None
    parameter_name: str | None = None
    overall_score: float = Field(ge=0.0, le=100.0)
    quality_grade: Literal["excellent", "good", "fair", "poor", "insufficient_data"]
    score_formula_note: str
    metric_scores: list[MetricScore]
    counts: QualityCounts
    temporal_coverage: TemporalCoverageSummary
    units_observed: list[str] = Field(default_factory=list)
    normalized_units_observed: list[str] = Field(default_factory=list)
    total_gaps_count: int = 0
    gaps: list[GapInterval] = Field(default_factory=list)
    issues: list[QualityIssue] = Field(default_factory=list)
    record_flags_summary: dict[str, int] = Field(default_factory=dict)
