"""Pydantic schemas for AirScope Lab Anomaly Detection Engine."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

AnomalyMethod = Literal["iqr", "zscore", "modified_zscore", "rolling"]

ANOMALY_DISCLAIMER = (
    "All flagged points are statistical deviations requiring contextual investigation. "
    "Flags do not automatically indicate sensor malfunction, nor do they constitute "
    "medical, epidemiological, or regulatory health-risk assessments."
)


class AnomalyConfig(BaseModel):
    """Configurable thresholds and active methods for anomaly screening."""

    methods: list[AnomalyMethod] = Field(
        default_factory=lambda: ["iqr", "zscore", "modified_zscore", "rolling"],
        min_length=1,
    )
    min_samples: int = Field(default=10, ge=3, le=1000)
    iqr_multiplier: float = Field(default=1.5, gt=0.0, le=10.0)
    zscore_threshold: float = Field(default=3.0, gt=0.5, le=10.0)
    modified_zscore_threshold: float = Field(default=3.5, gt=0.5, le=15.0)
    rolling_window: int = Field(default=24, ge=3, le=720)
    rolling_z_threshold: float = Field(default=3.0, gt=0.5, le=10.0)
    display_timezone: Literal["UTC", "Asia/Kolkata"] = "UTC"


class AnomalyRecord(BaseModel):
    """Individual statistical anomaly flag with full context and explanation."""

    timestamp_utc: datetime
    timestamp_display: str
    display_timezone: Literal["UTC", "Asia/Kolkata"]
    original_value: float | None = None
    raw_unit: str
    normalized_value: float
    normalized_unit: str
    method: AnomalyMethod
    score: float
    threshold: float
    direction: Literal["high", "low"]
    classification: Literal["statistical_flag_requires_investigation"] = (
        "statistical_flag_requires_investigation"
    )
    explanation: str


class MethodSummary(BaseModel):
    """Execution status and summary statistics for one statistical detector."""

    method: AnomalyMethod
    status: Literal["completed", "skipped_insufficient_samples", "skipped_zero_dispersion"]
    flagged_count: int = 0
    threshold: float
    parameters: dict[str, float | int] = Field(default_factory=dict)
    note: str


class AnomalyDetectionReport(BaseModel):
    """Complete anomaly screening report across requested statistical methods."""

    sensor_id: int | None = None
    parameter_name: str | None = None
    total_records_received: int
    valid_samples_evaluated: int
    skipped_missing_or_invalid_count: int
    display_timezone: Literal["UTC", "Asia/Kolkata"]
    disclaimer: str = ANOMALY_DISCLAIMER
    method_summaries: list[MethodSummary]
    anomalies: list[AnomalyRecord] = Field(default_factory=list)
