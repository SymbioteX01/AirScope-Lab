"""Phase 3 endpoints for ingestion persistence, quality, anomalies, and historical analytics."""

from __future__ import annotations

from datetime import UTC, date, datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Body, Depends, Path, Query
from fastapi.responses import Response
from pydantic import BaseModel, Field

from app.analytics.engine import analyze_history
from app.analytics.schemas import AnalyticsConfig, HistoricalAnalyticsReport
from app.anomalies.detector import detect_anomalies
from app.anomalies.schemas import AnomalyConfig, AnomalyDetectionReport, AnomalyMethod
from app.api.deps import get_app_settings, get_openaq_adapter, get_repository
from app.core.config import Settings
from app.core.exceptions import ValidationInputError
from app.ingestion.client import OpenAQAdapter
from app.ingestion.repository import MeasurementRepository
from app.ingestion.schemas import (
    APIEnvelope,
    NormalizedMeasurement,
    ProvenanceMetadata,
)
from app.quality.auditor import audit_measurements
from app.quality.schemas import QualityAuditReport, QualityConfig
from app.reporting.csv_exporter import (
    export_analytics_csv,
    export_anomalies_csv,
    export_measurements_csv,
    export_quality_csv,
    sanitize_filename,
)

router = APIRouter(prefix="/sensors", tags=["analysis"])

_MAX_OPENAQ_ID = (1 << 31) - 1
_VALID_METHODS: set[str] = {"iqr", "zscore", "modified_zscore", "rolling"}


class IngestionRunSummary(BaseModel):
    """Response payload for POST /sensors/{sensor_id}/ingest."""

    run_id: str
    sensor_id: int
    data_granularity: str
    records_received: int
    records_inserted: int
    records_deduplicated: int


class SensorWorkbenchSummary(BaseModel):
    """Frontend-ready combined summary for Phase 4 workbench consumption."""

    sensor_id: int
    data_source_used: Literal["stored", "live"]
    records_evaluated: int
    latest_ingestion_run: dict[str, object] | None = None
    quality: QualityAuditReport
    anomalies: AnomalyDetectionReport
    analytics: HistoricalAnalyticsReport
    time_series_preview: list[NormalizedMeasurement] = Field(default_factory=list)


def _to_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def _parse_methods(raw: str | None) -> list[AnomalyMethod]:
    if raw is None or not raw.strip():
        return ["iqr", "zscore", "modified_zscore", "rolling"]
    methods: list[AnomalyMethod] = []
    for part in raw.split(","):
        token = part.strip().lower()
        if not token:
            continue
        if token not in _VALID_METHODS:
            raise ValidationInputError(
                f"Unsupported anomaly method '{token}'. Valid options: {sorted(_VALID_METHODS)}."
            )
        methods.append(token)  # type: ignore[arg-type]
    if not methods:
        raise ValidationInputError("At least one anomaly detection method must be specified.")
    return methods


def _validate_window_args(
    data: Literal["measurements", "hours", "days", "years"],
    dt_from: datetime | None,
    dt_to: datetime | None,
    d_from: date | None,
    d_to: date | None,
) -> None:
    if data in ("measurements", "hours"):
        if d_from is not None or d_to is not None:
            raise ValidationInputError(
                f"Use datetime_from/datetime_to (not date_from/date_to) for data='{data}'."
            )
        if dt_from is not None and dt_to is not None and dt_from >= dt_to:
            raise ValidationInputError("datetime_from must be strictly earlier than datetime_to.")
    else:
        if dt_from is not None or dt_to is not None:
            raise ValidationInputError(
                f"Use date_from/date_to (not datetime_from/datetime_to) for data='{data}'."
            )
        if d_from is not None and d_to is not None and d_from >= d_to:
            raise ValidationInputError("date_from must be strictly earlier than date_to.")


def _resolve_measurements(
    *,
    adapter: OpenAQAdapter,
    repository: MeasurementRepository,
    sensor_id: int,
    source: Literal["auto", "stored", "live"],
    data: Literal["measurements", "hours", "days", "years"],
    datetime_from: datetime | None,
    datetime_to: datetime | None,
    date_from: date | None,
    date_to: date | None,
    page: int,
    limit: int,
    max_pages: int,
) -> tuple[list[NormalizedMeasurement], ProvenanceMetadata | None, Literal["stored", "live"]]:
    dt_from_utc = _to_utc(datetime_from)
    dt_to_utc = _to_utc(datetime_to)
    _validate_window_args(data, dt_from_utc, dt_to_utc, date_from, date_to)

    if source in ("auto", "stored"):
        stored = repository.load_measurements(
            sensor_id=sensor_id,
            data_granularity=data,
            datetime_from_utc=dt_from_utc,
            datetime_to_utc=dt_to_utc,
            date_from=date_from,
            date_to=date_to,
        )
        if stored or source == "stored":
            return stored, None, "stored"

    result = adapter.list_measurements(
        sensor_id=sensor_id,
        data=data,
        datetime_from=dt_from_utc,
        datetime_to=dt_to_utc,
        date_from=date_from,
        date_to=date_to,
        page=page,
        limit=limit,
        max_pages=max_pages,
    )
    repository.save_measurements(
        sensor_id=sensor_id,
        data_granularity=data,
        measurements=result.items,
        provenance=result.provenance,
    )
    return result.items, result.provenance, "live"


@router.post("/{sensor_id}/ingest", response_model=APIEnvelope[IngestionRunSummary])
def ingest_sensor_measurements(
    adapter: Annotated[OpenAQAdapter, Depends(get_openaq_adapter)],
    repository: Annotated[MeasurementRepository, Depends(get_repository)],
    sensor_id: Annotated[int, Path(ge=1, le=_MAX_OPENAQ_ID)],
    data: Literal["measurements", "hours", "days", "years"] = "hours",
    datetime_from: Annotated[
        datetime | None,
        Query(description="UTC/ISO-8601 start timestamp for 'measurements' or 'hours'."),
    ] = None,
    datetime_to: Annotated[
        datetime | None,
        Query(description="UTC/ISO-8601 end timestamp for 'measurements' or 'hours'."),
    ] = None,
    date_from: Annotated[
        date | None,
        Query(description="Start date YYYY-MM-DD for 'days' or 'years'."),
    ] = None,
    date_to: Annotated[
        date | None,
        Query(description="End date YYYY-MM-DD for 'days' or 'years'."),
    ] = None,
    page: Annotated[int, Query(ge=1, le=1000)] = 1,
    limit: Annotated[int, Query(ge=1, le=1000)] = 1000,
    max_pages: Annotated[int, Query(ge=1, le=20)] = 1,
) -> APIEnvelope[IngestionRunSummary]:
    """Fetch bounded OpenAQ measurements and persist them with provenance & deduplication."""
    result = adapter.list_measurements(
        sensor_id=sensor_id,
        data=data,
        datetime_from=_to_utc(datetime_from),
        datetime_to=_to_utc(datetime_to),
        date_from=date_from,
        date_to=date_to,
        page=page,
        limit=limit,
        max_pages=max_pages,
    )
    persisted = repository.save_measurements(
        sensor_id=sensor_id,
        data_granularity=data,
        measurements=result.items,
        provenance=result.provenance,
    )
    return APIEnvelope(
        data=IngestionRunSummary(
            run_id=persisted.run_id,
            sensor_id=persisted.sensor_id,
            data_granularity=data,
            records_received=persisted.records_received,
            records_inserted=persisted.records_inserted,
            records_deduplicated=persisted.records_deduplicated,
        ),
        meta=result.meta,
        provenance=result.provenance,
    )


@router.get("/{sensor_id}/quality", response_model=APIEnvelope[QualityAuditReport])
def get_sensor_quality_audit(
    adapter: Annotated[OpenAQAdapter, Depends(get_openaq_adapter)],
    repository: Annotated[MeasurementRepository, Depends(get_repository)],
    sensor_id: Annotated[int, Path(ge=1, le=_MAX_OPENAQ_ID)],
    source: Literal["auto", "stored", "live"] = "auto",
    data: Literal["measurements", "hours", "days", "years"] = "hours",
    datetime_from: Annotated[datetime | None, Query()] = None,
    datetime_to: Annotated[datetime | None, Query()] = None,
    date_from: Annotated[date | None, Query()] = None,
    date_to: Annotated[date | None, Query()] = None,
    expected_interval_seconds: Annotated[float | None, Query(gt=0.0, le=86400.0 * 366)] = None,
    gap_multiplier: Annotated[float, Query(gt=1.0, le=10.0)] = 1.5,
    stale_after_hours: Annotated[float, Query(gt=0.0, le=8760.0)] = 24.0,
    page: Annotated[int, Query(ge=1, le=1000)] = 1,
    limit: Annotated[int, Query(ge=1, le=1000)] = 1000,
    max_pages: Annotated[int, Query(ge=1, le=20)] = 1,
) -> APIEnvelope[QualityAuditReport]:
    """Run the explainable Data Quality Auditor on stored or live OpenAQ measurements."""
    records, provenance, _ = _resolve_measurements(
        adapter=adapter,
        repository=repository,
        sensor_id=sensor_id,
        source=source,
        data=data,
        datetime_from=datetime_from,
        datetime_to=datetime_to,
        date_from=date_from,
        date_to=date_to,
        page=page,
        limit=limit,
        max_pages=max_pages,
    )
    cfg = QualityConfig(
        expected_interval_seconds=expected_interval_seconds,
        gap_multiplier=gap_multiplier,
        stale_after_hours=stale_after_hours,
    )
    report = audit_measurements(
        records,
        sensor_id=sensor_id,
        config=cfg,
        window_start_utc=_to_utc(datetime_from),
        window_end_utc=_to_utc(datetime_to),
    )
    return APIEnvelope(data=report, provenance=provenance)


@router.post("/{sensor_id}/quality", response_model=APIEnvelope[QualityAuditReport])
def run_custom_sensor_quality_audit(
    adapter: Annotated[OpenAQAdapter, Depends(get_openaq_adapter)],
    repository: Annotated[MeasurementRepository, Depends(get_repository)],
    sensor_id: Annotated[int, Path(ge=1, le=_MAX_OPENAQ_ID)],
    config: Annotated[QualityConfig, Body()],
    source: Literal["auto", "stored", "live"] = "auto",
    data: Literal["measurements", "hours", "days", "years"] = "hours",
    datetime_from: Annotated[datetime | None, Query()] = None,
    datetime_to: Annotated[datetime | None, Query()] = None,
    date_from: Annotated[date | None, Query()] = None,
    date_to: Annotated[date | None, Query()] = None,
    page: Annotated[int, Query(ge=1, le=1000)] = 1,
    limit: Annotated[int, Query(ge=1, le=1000)] = 1000,
    max_pages: Annotated[int, Query(ge=1, le=20)] = 1,
) -> APIEnvelope[QualityAuditReport]:
    """Run the Data Quality Auditor with full custom QualityConfig thresholds."""
    records, provenance, _ = _resolve_measurements(
        adapter=adapter,
        repository=repository,
        sensor_id=sensor_id,
        source=source,
        data=data,
        datetime_from=datetime_from,
        datetime_to=datetime_to,
        date_from=date_from,
        date_to=date_to,
        page=page,
        limit=limit,
        max_pages=max_pages,
    )
    report = audit_measurements(
        records,
        sensor_id=sensor_id,
        config=config,
        window_start_utc=_to_utc(datetime_from),
        window_end_utc=_to_utc(datetime_to),
    )
    return APIEnvelope(data=report, provenance=provenance)


@router.get("/{sensor_id}/anomalies", response_model=APIEnvelope[AnomalyDetectionReport])
def get_sensor_anomalies(
    adapter: Annotated[OpenAQAdapter, Depends(get_openaq_adapter)],
    repository: Annotated[MeasurementRepository, Depends(get_repository)],
    sensor_id: Annotated[int, Path(ge=1, le=_MAX_OPENAQ_ID)],
    source: Literal["auto", "stored", "live"] = "auto",
    data: Literal["measurements", "hours", "days", "years"] = "hours",
    methods: Annotated[
        str | None,
        Query(description="Comma-separated methods: iqr,zscore,modified_zscore,rolling"),
    ] = None,
    min_samples: Annotated[int, Query(ge=3, le=1000)] = 10,
    iqr_multiplier: Annotated[float, Query(gt=0.0, le=10.0)] = 1.5,
    zscore_threshold: Annotated[float, Query(gt=0.5, le=10.0)] = 3.0,
    modified_zscore_threshold: Annotated[float, Query(gt=0.5, le=15.0)] = 3.5,
    rolling_window: Annotated[int, Query(ge=3, le=720)] = 24,
    rolling_z_threshold: Annotated[float, Query(gt=0.5, le=10.0)] = 3.0,
    display_timezone: Literal["UTC", "Asia/Kolkata"] = "UTC",
    datetime_from: Annotated[datetime | None, Query()] = None,
    datetime_to: Annotated[datetime | None, Query()] = None,
    date_from: Annotated[date | None, Query()] = None,
    date_to: Annotated[date | None, Query()] = None,
    page: Annotated[int, Query(ge=1, le=1000)] = 1,
    limit: Annotated[int, Query(ge=1, le=1000)] = 1000,
    max_pages: Annotated[int, Query(ge=1, le=20)] = 1,
) -> APIEnvelope[AnomalyDetectionReport]:
    """Run statistical anomaly screening (IQR, Z-score, Modified Z-score, Rolling)."""
    records, provenance, _ = _resolve_measurements(
        adapter=adapter,
        repository=repository,
        sensor_id=sensor_id,
        source=source,
        data=data,
        datetime_from=datetime_from,
        datetime_to=datetime_to,
        date_from=date_from,
        date_to=date_to,
        page=page,
        limit=limit,
        max_pages=max_pages,
    )
    cfg = AnomalyConfig(
        methods=_parse_methods(methods),
        min_samples=min_samples,
        iqr_multiplier=iqr_multiplier,
        zscore_threshold=zscore_threshold,
        modified_zscore_threshold=modified_zscore_threshold,
        rolling_window=rolling_window,
        rolling_z_threshold=rolling_z_threshold,
        display_timezone=display_timezone,
    )
    report = detect_anomalies(records, sensor_id=sensor_id, config=cfg)
    return APIEnvelope(data=report, provenance=provenance)


@router.get("/{sensor_id}/analytics", response_model=APIEnvelope[HistoricalAnalyticsReport])
def get_sensor_analytics(
    adapter: Annotated[OpenAQAdapter, Depends(get_openaq_adapter)],
    repository: Annotated[MeasurementRepository, Depends(get_repository)],
    sensor_id: Annotated[int, Path(ge=1, le=_MAX_OPENAQ_ID)],
    source: Literal["auto", "stored", "live"] = "auto",
    data: Literal["measurements", "hours", "days", "years"] = "hours",
    granularity: Literal["hourly", "daily", "monthly"] = "daily",
    display_timezone: Literal["UTC", "Asia/Kolkata"] = "UTC",
    stale_after_hours: Annotated[float, Query(gt=0.0, le=8760.0)] = 24.0,
    datetime_from: Annotated[datetime | None, Query()] = None,
    datetime_to: Annotated[datetime | None, Query()] = None,
    date_from: Annotated[date | None, Query()] = None,
    date_to: Annotated[date | None, Query()] = None,
    page: Annotated[int, Query(ge=1, le=1000)] = 1,
    limit: Annotated[int, Query(ge=1, le=1000)] = 1000,
    max_pages: Annotated[int, Query(ge=1, le=20)] = 1,
) -> APIEnvelope[HistoricalAnalyticsReport]:
    """Compute hourly/daily/monthly historical aggregations, trends, and period comparisons."""
    records, provenance, _ = _resolve_measurements(
        adapter=adapter,
        repository=repository,
        sensor_id=sensor_id,
        source=source,
        data=data,
        datetime_from=datetime_from,
        datetime_to=datetime_to,
        date_from=date_from,
        date_to=date_to,
        page=page,
        limit=limit,
        max_pages=max_pages,
    )
    cfg = AnalyticsConfig(
        granularity=granularity,
        display_timezone=display_timezone,
        stale_after_hours=stale_after_hours,
    )
    report = analyze_history(records, sensor_id=sensor_id, config=cfg)
    return APIEnvelope(data=report, provenance=provenance)


@router.get("/{sensor_id}/summary", response_model=APIEnvelope[SensorWorkbenchSummary])
def get_sensor_workbench_summary(
    adapter: Annotated[OpenAQAdapter, Depends(get_openaq_adapter)],
    repository: Annotated[MeasurementRepository, Depends(get_repository)],
    sensor_id: Annotated[int, Path(ge=1, le=_MAX_OPENAQ_ID)],
    source: Literal["auto", "stored", "live"] = "auto",
    data: Literal["measurements", "hours", "days", "years"] = "hours",
    granularity: Literal["hourly", "daily", "monthly"] = "daily",
    display_timezone: Literal["UTC", "Asia/Kolkata"] = "Asia/Kolkata",
    datetime_from: Annotated[datetime | None, Query()] = None,
    datetime_to: Annotated[datetime | None, Query()] = None,
    date_from: Annotated[date | None, Query()] = None,
    date_to: Annotated[date | None, Query()] = None,
    page: Annotated[int, Query(ge=1, le=1000)] = 1,
    limit: Annotated[int, Query(ge=1, le=1000)] = 1000,
    max_pages: Annotated[int, Query(ge=1, le=20)] = 1,
) -> APIEnvelope[SensorWorkbenchSummary]:
    """Unified frontend-ready bundle returning quality, anomalies, and analytics together."""
    records, provenance, source_used = _resolve_measurements(
        adapter=adapter,
        repository=repository,
        sensor_id=sensor_id,
        source=source,
        data=data,
        datetime_from=datetime_from,
        datetime_to=datetime_to,
        date_from=date_from,
        date_to=date_to,
        page=page,
        limit=limit,
        max_pages=max_pages,
    )
    quality = audit_measurements(
        records,
        sensor_id=sensor_id,
        window_start_utc=_to_utc(datetime_from),
        window_end_utc=_to_utc(datetime_to),
    )
    anomalies = detect_anomalies(
        records,
        sensor_id=sensor_id,
        config=AnomalyConfig(display_timezone=display_timezone),
    )
    analytics = analyze_history(
        records,
        sensor_id=sensor_id,
        config=AnalyticsConfig(granularity=granularity, display_timezone=display_timezone),
    )
    latest_run = repository.get_latest_ingestion_run(sensor_id)
    summary = SensorWorkbenchSummary(
        sensor_id=sensor_id,
        data_source_used=source_used,
        records_evaluated=len(records),
        latest_ingestion_run=latest_run,
        quality=quality,
        anomalies=anomalies,
        analytics=analytics,
        time_series_preview=records[:200],
    )
    return APIEnvelope(data=summary, provenance=provenance)


@router.get("/{sensor_id}/export/csv")
def export_sensor_csv(
    adapter: Annotated[OpenAQAdapter, Depends(get_openaq_adapter)],
    repository: Annotated[MeasurementRepository, Depends(get_repository)],
    settings: Annotated[Settings, Depends(get_app_settings)],
    sensor_id: Annotated[int, Path(ge=1, le=_MAX_OPENAQ_ID)],
    dataset: Literal["measurements", "quality", "anomalies", "analytics"] = "measurements",
    source: Literal["auto", "stored", "live"] = "auto",
    data: Literal["measurements", "hours", "days", "years"] = "hours",
    granularity: Literal["hourly", "daily", "monthly"] = "daily",
    display_timezone: Literal["UTC", "Asia/Kolkata"] = "Asia/Kolkata",
    datetime_from: Annotated[datetime | None, Query()] = None,
    datetime_to: Annotated[datetime | None, Query()] = None,
    date_from: Annotated[date | None, Query()] = None,
    date_to: Annotated[date | None, Query()] = None,
    page: Annotated[int, Query(ge=1, le=1000)] = 1,
    limit: Annotated[int, Query(ge=1, le=1000)] = 1000,
    max_pages: Annotated[int, Query(ge=1, le=20)] = 1,
) -> Response:
    """Export ad-hoc sensor measurements, quality, anomalies, or analytics as safe CSV."""
    records, provenance, _ = _resolve_measurements(
        adapter=adapter,
        repository=repository,
        sensor_id=sensor_id,
        source=source,
        data=data,
        datetime_from=datetime_from,
        datetime_to=datetime_to,
        date_from=date_from,
        date_to=date_to,
        page=page,
        limit=limit,
        max_pages=max_pages,
    )
    licenses = provenance.licenses if provenance else []
    if dataset == "measurements":
        csv_text = export_measurements_csv(
            records,
            sensor_id=sensor_id,
            max_rows=settings.max_export_rows,
            provenance=provenance,
            licenses=licenses,
        )
    elif dataset == "quality":
        q = audit_measurements(
            records,
            sensor_id=sensor_id,
            window_start_utc=_to_utc(datetime_from),
            window_end_utc=_to_utc(datetime_to),
        )
        csv_text = export_quality_csv(q, provenance=provenance, licenses=licenses)
    elif dataset == "anomalies":
        anom = detect_anomalies(
            records,
            sensor_id=sensor_id,
            config=AnomalyConfig(display_timezone=display_timezone),
        )
        csv_text = export_anomalies_csv(
            anom,
            max_rows=settings.max_export_rows,
            provenance=provenance,
            licenses=licenses,
        )
    else:
        an = analyze_history(
            records,
            sensor_id=sensor_id,
            config=AnalyticsConfig(granularity=granularity, display_timezone=display_timezone),
        )
        csv_text = export_analytics_csv(
            an,
            max_rows=settings.max_export_rows,
            provenance=provenance,
            licenses=licenses,
        )

    filename = sanitize_filename(f"airscope_sensor_{sensor_id}_{dataset}.csv")
    return Response(
        content=csv_text,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
