"""Pydantic schemas for normalized OpenAQ v3 data, provenance, and API envelopes."""

from __future__ import annotations

from datetime import datetime
from typing import Generic, Literal, TypeVar

from pydantic import BaseModel, Field

T = TypeVar("T")

NON_AFFILIATION_NOTICE = (
    "AirScope Lab is an independent research workbench and is not affiliated with, "
    "sponsored by, or endorsed by OpenAQ, CPCB, or MPCB."
)
ATTRIBUTION_NOTICE = (
    "Environmental data retrieved via official OpenAQ API v3 (https://docs.openaq.org/) "
    "using the official openaq Python SDK (Apache-2.0). Source attribution and provider "
    "license constraints must be preserved in all downstream exports and reports."
)


class LicenseMetadata(BaseModel):
    """Normalized OpenAQ v3 `/v3/licenses` governance record."""

    id: int
    name: str
    commercial_use_allowed: bool | None = None
    attribution_required: bool | None = None
    share_alike_required: bool | None = None
    modification_allowed: bool | None = None
    redistribution_allowed: bool | None = None
    source_url: str | None = None


class ProvenanceMetadata(BaseModel):
    """Provenance and license ledger attached to every ingestion response."""

    source_platform: str = "OpenAQ API v3"
    sdk_name: str = "openaq-python"
    sdk_version: str
    retrieved_at_utc: datetime
    endpoint: str
    query_params: dict[str, object] = Field(default_factory=dict)
    cache_hit: bool = False
    pages_fetched: int = 1
    rate_limit: dict[str, int | float | None] = Field(default_factory=dict)
    non_affiliation_notice: str = NON_AFFILIATION_NOTICE
    attribution_notice: str = ATTRIBUTION_NOTICE
    licenses: list[LicenseMetadata] = Field(default_factory=list)


class PaginationMeta(BaseModel):
    """Pagination metadata returned by list endpoints."""

    page: int = 1
    limit: int = 100
    found: int | str | None = None
    returned: int = 0
    pages_fetched: int = 1
    truncated: bool = False


class NormalizedCoordinates(BaseModel):
    """WGS84 geographic coordinates."""

    latitude: float = Field(ge=-90.0, le=90.0)
    longitude: float = Field(ge=-180.0, le=180.0)


class NormalizedEntityRef(BaseModel):
    """Minimal reference to an owner, provider, or instrument."""

    id: int | None = None
    name: str


class NormalizedCountry(BaseModel):
    """Country reference."""

    id: int | None = None
    code: str | None = None
    name: str


class NormalizedCoverage(BaseModel):
    """Data coverage summary reported by OpenAQ for a sensor or period."""

    expected_count: int | None = None
    expected_interval: str | None = None
    observed_count: int | None = None
    observed_interval: str | None = None
    percent_complete: float | None = None
    percent_coverage: float | None = None
    datetime_from_utc: datetime | None = None
    datetime_to_utc: datetime | None = None


class NormalizedSummary(BaseModel):
    """Descriptive summary statistics reported by OpenAQ."""

    min: float | None = None
    q02: float | None = None
    q25: float | None = None
    median: float | None = None
    q75: float | None = None
    q98: float | None = None
    max: float | None = None
    sd: float | None = None
    avg: float | None = None


class NormalizedSensorSummary(BaseModel):
    """Sensor metadata attached to a location or sensor detail query."""

    id: int
    name: str
    parameter_id: int | None = None
    parameter_name: str
    parameter_display_name: str | None = None
    units: str
    datetime_first_utc: datetime | None = None
    datetime_last_utc: datetime | None = None
    coverage: NormalizedCoverage | None = None
    latest_value: float | None = None
    latest_datetime_utc: datetime | None = None
    summary: NormalizedSummary | None = None


class NormalizedLocation(BaseModel):
    """Normalized OpenAQ monitoring location with actual freshness metrics."""

    id: int
    name: str
    locality: str | None = None
    timezone: str | None = None
    country: NormalizedCountry | None = None
    owner: NormalizedEntityRef | None = None
    provider: NormalizedEntityRef | None = None
    is_mobile: bool | None = None
    is_monitor: bool | None = None
    instruments: list[NormalizedEntityRef] = Field(default_factory=list)
    sensors: list[NormalizedSensorSummary] = Field(default_factory=list)
    coordinates: NormalizedCoordinates | None = None
    bounds: tuple[float, float, float, float] | None = None
    distance_meters: float | None = None
    datetime_first_utc: datetime | None = None
    datetime_last_utc: datetime | None = None
    freshness_seconds: float | None = None
    license_ids: list[int] = Field(default_factory=list)


class NormalizedLatestReading(BaseModel):
    """Normalized latest observation for a sensor at a location."""

    locations_id: int
    sensors_id: int
    datetime_utc: datetime | None = None
    datetime_local: str | None = None
    value: float | None = None
    is_missing: bool
    is_zero: bool
    coordinates: NormalizedCoordinates | None = None


class NormalizedMeasurement(BaseModel):
    """Normalized measurement preserving raw values/units and distinguishing missing vs. zero."""

    period_label: str | None = None
    interval: str | None = None
    datetime_from_utc: datetime | None = None
    datetime_to_utc: datetime | None = None
    datetime_from_local: str | None = None
    datetime_to_local: str | None = None
    parameter_id: int | None = None
    parameter_name: str
    parameter_display_name: str | None = None
    raw_value: float | None = None
    raw_unit: str
    normalized_value: float | None = None
    normalized_unit: str
    unit_conversion_note: str | None = None
    is_missing: bool
    is_zero: bool
    quality_flags: list[str] = Field(default_factory=list)
    coverage: NormalizedCoverage | None = None
    summary: NormalizedSummary | None = None


class APIEnvelope(BaseModel, Generic[T]):
    """Standard AirScope Lab success response envelope."""

    status: Literal["ok"] = "ok"
    data: T
    meta: PaginationMeta | None = None
    provenance: ProvenanceMetadata | None = None


class ErrorEnvelope(BaseModel):
    """Standard AirScope Lab error response envelope."""

    status: Literal["error"] = "error"
    error_code: str
    message: str
    details: dict[str, object] = Field(default_factory=dict)
