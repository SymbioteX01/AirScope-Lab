"""Pydantic schemas for reproducible research workspaces, runs, and run comparisons."""

from __future__ import annotations

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field, model_validator

from app.analytics.schemas import AnalyticsConfig, HistoricalAnalyticsReport
from app.anomalies.schemas import AnomalyConfig, AnomalyDetectionReport
from app.ingestion.schemas import LicenseMetadata, ProvenanceMetadata
from app.quality.schemas import QualityAuditReport, QualityConfig

_MAX_OPENAQ_ID = (1 << 31) - 1


def _validate_window_fields(
    granularity: str,
    dt_from: datetime | None,
    dt_to: datetime | None,
    d_from: date | None,
    d_to: date | None,
) -> None:
    if granularity in ("measurements", "hours"):
        if d_from is not None or d_to is not None:
            raise ValueError(
                f"Use datetime_from_utc/datetime_to_utc (not date_from/date_to) "
                f"for '{granularity}'."
            )
        if dt_from is not None and dt_to is not None and dt_from >= dt_to:
            raise ValueError("datetime_from_utc must be strictly earlier than datetime_to_utc.")
    else:
        if dt_from is not None or dt_to is not None:
            raise ValueError(
                f"Use date_from/date_to (not datetime_from_utc/datetime_to_utc) "
                f"for '{granularity}'."
            )
        if d_from is not None and d_to is not None and d_from >= d_to:
            raise ValueError("date_from must be strictly earlier than date_to.")


class WorkspaceCreate(BaseModel):
    """Payload to create a saved reproducible research workspace."""

    name: str = Field(min_length=2, max_length=160)
    description: str | None = Field(default=None, max_length=2000)
    location_id: int = Field(ge=1, le=_MAX_OPENAQ_ID)
    location_name: str | None = Field(default=None, max_length=255)
    sensor_id: int = Field(ge=1, le=_MAX_OPENAQ_ID)
    parameter_name: str | None = Field(default=None, max_length=64)
    parameter_display_name: str | None = Field(default=None, max_length=128)
    units: str | None = Field(default=None, max_length=64)
    data_granularity: Literal["measurements", "hours", "days", "years"] = "hours"
    datetime_from_utc: datetime | None = None
    datetime_to_utc: datetime | None = None
    date_from: date | None = None
    date_to: date | None = None
    display_timezone: Literal["UTC", "Asia/Kolkata"] = "Asia/Kolkata"
    source_mode: Literal["auto", "stored", "live"] = "auto"
    quality_config: QualityConfig = Field(default_factory=QualityConfig)
    anomaly_config: AnomalyConfig = Field(default_factory=AnomalyConfig)
    analytics_config: AnalyticsConfig = Field(default_factory=AnalyticsConfig)
    notes: str | None = Field(default=None, max_length=4000)

    @model_validator(mode="after")
    def _validate_window(self) -> WorkspaceCreate:
        _validate_window_fields(
            self.data_granularity,
            self.datetime_from_utc,
            self.datetime_to_utc,
            self.date_from,
            self.date_to,
        )
        return self


class WorkspaceUpdate(BaseModel):
    """Partial update payload for an existing research workspace."""

    name: str | None = Field(default=None, min_length=2, max_length=160)
    description: str | None = Field(default=None, max_length=2000)
    location_id: int | None = Field(default=None, ge=1, le=_MAX_OPENAQ_ID)
    location_name: str | None = Field(default=None, max_length=255)
    sensor_id: int | None = Field(default=None, ge=1, le=_MAX_OPENAQ_ID)
    parameter_name: str | None = Field(default=None, max_length=64)
    parameter_display_name: str | None = Field(default=None, max_length=128)
    units: str | None = Field(default=None, max_length=64)
    data_granularity: Literal["measurements", "hours", "days", "years"] | None = None
    datetime_from_utc: datetime | None = None
    datetime_to_utc: datetime | None = None
    date_from: date | None = None
    date_to: date | None = None
    display_timezone: Literal["UTC", "Asia/Kolkata"] | None = None
    source_mode: Literal["auto", "stored", "live"] | None = None
    quality_config: QualityConfig | None = None
    anomaly_config: AnomalyConfig | None = None
    analytics_config: AnalyticsConfig | None = None
    notes: str | None = Field(default=None, max_length=4000)


class WorkspaceRecord(BaseModel):
    """Persisted reproducible research workspace representation."""

    id: str
    name: str
    description: str | None = None
    location_id: int
    location_name: str | None = None
    sensor_id: int
    parameter_name: str | None = None
    parameter_display_name: str | None = None
    units: str | None = None
    data_granularity: Literal["measurements", "hours", "days", "years"]
    datetime_from_utc: datetime | None = None
    datetime_to_utc: datetime | None = None
    date_from: date | None = None
    date_to: date | None = None
    display_timezone: Literal["UTC", "Asia/Kolkata"]
    source_mode: Literal["auto", "stored", "live"]
    quality_config: QualityConfig
    anomaly_config: AnomalyConfig
    analytics_config: AnalyticsConfig
    notes: str | None = None
    created_at_utc: datetime
    updated_at_utc: datetime


class RunExecuteRequest(BaseModel):
    """Request payload to execute an ad-hoc or workspace-backed research run."""

    workspace_id: str | None = None
    location_id: int = Field(ge=1, le=_MAX_OPENAQ_ID)
    location_name: str | None = Field(default=None, max_length=255)
    sensor_id: int = Field(ge=1, le=_MAX_OPENAQ_ID)
    parameter_name: str | None = Field(default=None, max_length=64)
    units: str | None = Field(default=None, max_length=64)
    data_granularity: Literal["measurements", "hours", "days", "years"] = "hours"
    datetime_from_utc: datetime | None = None
    datetime_to_utc: datetime | None = None
    date_from: date | None = None
    date_to: date | None = None
    display_timezone: Literal["UTC", "Asia/Kolkata"] = "Asia/Kolkata"
    source_mode: Literal["auto", "stored", "live"] = "auto"
    quality_config: QualityConfig = Field(default_factory=QualityConfig)
    anomaly_config: AnomalyConfig = Field(default_factory=AnomalyConfig)
    analytics_config: AnalyticsConfig = Field(default_factory=AnalyticsConfig)
    limit: int = Field(default=500, ge=1, le=1000)
    max_pages: int = Field(default=1, ge=1, le=20)

    @model_validator(mode="after")
    def _validate_window(self) -> RunExecuteRequest:
        _validate_window_fields(
            self.data_granularity,
            self.datetime_from_utc,
            self.datetime_to_utc,
            self.date_from,
            self.date_to,
        )
        return self


class ResearchRunRecord(BaseModel):
    """Immutable snapshot of a completed, partial-success, or failed research run."""

    id: str
    workspace_id: str | None = None
    workspace_name_snapshot: str | None = None
    location_id: int
    location_name: str | None = None
    sensor_id: int
    parameter_name: str | None = None
    units: str | None = None
    data_granularity: Literal["measurements", "hours", "days", "years"]
    datetime_from_utc: datetime | None = None
    datetime_to_utc: datetime | None = None
    date_from: date | None = None
    date_to: date | None = None
    display_timezone: Literal["UTC", "Asia/Kolkata"]
    source_mode: Literal["auto", "stored", "live"]
    data_source_used: Literal["stored", "live"] | None = None
    ingestion_run_id: str | None = None
    records_evaluated: int = 0
    status: Literal["success", "partial_success", "failed"]
    error_message: str | None = None
    quality_config: QualityConfig
    quality_result: QualityAuditReport | None = None
    anomaly_config: AnomalyConfig
    anomaly_result: AnomalyDetectionReport | None = None
    analytics_config: AnalyticsConfig
    analytics_result: HistoricalAnalyticsReport | None = None
    provenance: ProvenanceMetadata | None = None
    licenses: list[LicenseMetadata] = Field(default_factory=list)
    executed_at_utc: datetime


class RunComparisonDiffItem(BaseModel):
    """Single configuration or metric difference across two research runs."""

    field: str
    run_a_value: object
    run_b_value: object
    delta: float | None = None


class RunComparisonResult(BaseModel):
    """Structured comparison between two reproducible research runs."""

    run_a_id: str
    run_b_id: str
    configuration_differences: list[RunComparisonDiffItem] = Field(default_factory=list)
    metric_differences: list[RunComparisonDiffItem] = Field(default_factory=list)
    note: str
