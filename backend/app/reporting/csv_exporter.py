"""CSV export utilities with formula-injection protection and provenance headers."""

from __future__ import annotations

import csv
import io
import re
from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Literal

from app.analytics.schemas import HistoricalAnalyticsReport
from app.anomalies.schemas import AnomalyDetectionReport
from app.core.exceptions import ValidationInputError
from app.ingestion.schemas import (
    ATTRIBUTION_NOTICE,
    NON_AFFILIATION_NOTICE,
    LicenseMetadata,
    NormalizedMeasurement,
    ProvenanceMetadata,
)
from app.quality.schemas import QualityAuditReport
from app.workspace.schemas import ResearchRunRecord

ExportDatasetType = Literal[
    "measurements",
    "quality",
    "anomalies",
    "analytics",
    "run_metadata",
]

_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")
_SAFE_FILENAME_RE = re.compile(r"[^A-Za-z0-9._-]+")


def sanitize_csv_text(value: object) -> str:
    """Prevent CSV formula injection (CWE-1236) and strip embedded newlines."""
    if value is None:
        return ""
    text = str(value).replace("\r", " ").replace("\n", " ")
    stripped = text.lstrip()
    if stripped and stripped[0] in _FORMULA_PREFIXES:
        return f"'{text}"
    return text


def sanitize_filename(raw_name: str, *, default: str = "airscope_export.csv") -> str:
    """Produce a safe single-segment filename without path traversal."""
    base = raw_name.replace("\\", "/").split("/")[-1].strip()
    cleaned = _SAFE_FILENAME_RE.sub("_", base).strip("._")
    return cleaned or default


def _format_num(value: float | int | None) -> str:
    if value is None:
        return ""
    return str(value)


def _format_dt(dt: datetime | None) -> str:
    if dt is None:
        return ""
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC).isoformat()
    return dt.astimezone(UTC).isoformat()


def _write_provenance_comments(
    buf: io.StringIO,
    *,
    dataset: ExportDatasetType,
    generated_at_utc: datetime,
    sensor_id: int | None,
    run_id: str | None = None,
    provenance: ProvenanceMetadata | None = None,
    licenses: Sequence[LicenseMetadata] = (),
    snapshot_note: str | None = None,
) -> None:
    lic_names = (
        "; ".join(f"{lic.name} (attr_req={lic.attribution_required})" for lic in licenses)
        or "See OpenAQ /v3/licenses"
    )
    source_platform = sanitize_csv_text(
        provenance.source_platform if provenance else "OpenAQ API v3"
    )
    meta_lines = [
        f"# AirScope Lab CSV Export ({dataset})",
        f"# generated_at_utc={_format_dt(generated_at_utc)}",
        f"# sensor_id={sensor_id if sensor_id is not None else 'unspecified'}",
        f"# research_run_id={sanitize_csv_text(run_id or 'ad_hoc')}",
        f"# source_platform={source_platform}",
        f"# licenses={sanitize_csv_text(lic_names)}",
        f"# attribution={sanitize_csv_text(ATTRIBUTION_NOTICE)}",
        f"# disclaimer={sanitize_csv_text(NON_AFFILIATION_NOTICE)}",
    ]
    if snapshot_note:
        meta_lines.append(f"# snapshot_integrity={sanitize_csv_text(snapshot_note)}")
    for line in meta_lines:
        buf.write(f"{line}\n")


def export_measurements_csv(
    measurements: Sequence[NormalizedMeasurement],
    *,
    sensor_id: int | None,
    max_rows: int = 50000,
    run_id: str | None = None,
    provenance: ProvenanceMetadata | None = None,
    licenses: Sequence[LicenseMetadata] = (),
    snapshot_note: str | None = None,
) -> str:
    """Export normalized measurements preserving 0.0 vs. missing and full units."""
    if len(measurements) > max_rows:
        raise ValidationInputError(
            f"Requested export has {len(measurements)} rows, exceeding max_export_rows={max_rows}."
        )
    buf = io.StringIO()
    _write_provenance_comments(
        buf,
        dataset="measurements",
        generated_at_utc=datetime.now(UTC),
        sensor_id=sensor_id,
        run_id=run_id,
        provenance=provenance,
        licenses=licenses,
        snapshot_note=snapshot_note,
    )
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(
        [
            "datetime_from_utc",
            "datetime_to_utc",
            "datetime_from_local",
            "parameter_name",
            "raw_value",
            "raw_unit",
            "normalized_value",
            "normalized_unit",
            "is_missing",
            "is_zero",
            "quality_flags",
            "unit_conversion_note",
        ]
    )
    for m in measurements:
        writer.writerow(
            [
                _format_dt(m.datetime_from_utc),
                _format_dt(m.datetime_to_utc),
                sanitize_csv_text(m.datetime_from_local),
                sanitize_csv_text(m.parameter_name),
                "" if m.is_missing else _format_num(m.raw_value),
                sanitize_csv_text(m.raw_unit),
                "" if m.is_missing else _format_num(m.normalized_value),
                sanitize_csv_text(m.normalized_unit),
                str(m.is_missing).lower(),
                str(m.is_zero).lower(),
                sanitize_csv_text(";".join(m.quality_flags)),
                sanitize_csv_text(m.unit_conversion_note),
            ]
        )
    return buf.getvalue()


def export_quality_csv(
    report: QualityAuditReport,
    *,
    run_id: str | None = None,
    provenance: ProvenanceMetadata | None = None,
    licenses: Sequence[LicenseMetadata] = (),
) -> str:
    """Export quality sub-scores, counts, coverage, gaps, and issues to CSV."""
    buf = io.StringIO()
    _write_provenance_comments(
        buf,
        dataset="quality",
        generated_at_utc=datetime.now(UTC),
        sensor_id=report.sensor_id,
        run_id=run_id,
        provenance=provenance,
        licenses=licenses,
    )
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(["section", "key", "value", "detail"])
    writer.writerow(
        ["summary", "overall_score", _format_num(report.overall_score), report.quality_grade]
    )
    writer.writerow(["summary", "parameter_name", sanitize_csv_text(report.parameter_name), ""])
    writer.writerow(
        [
            "summary",
            "units_observed",
            sanitize_csv_text(";".join(report.normalized_units_observed)),
            "",
        ]
    )
    for ms in report.metric_scores:
        writer.writerow(
            [
                "metric_score",
                sanitize_csv_text(ms.name),
                _format_num(ms.score),
                sanitize_csv_text(f"weight={ms.weight}; {ms.explanation}"),
            ]
        )
    for k, v in report.counts.model_dump().items():
        writer.writerow(["counts", k, str(v), ""])
    for k, v in report.temporal_coverage.model_dump(mode="json").items():
        writer.writerow(["temporal_coverage", k, sanitize_csv_text(v), ""])
    for gap in report.gaps:
        writer.writerow(
            [
                "sampling_gap",
                f"{_format_dt(gap.start_utc)} -> {_format_dt(gap.end_utc)}",
                _format_num(gap.duration_seconds),
                f"missing_intervals_estimated={gap.missing_intervals_estimated}",
            ]
        )
    for issue in report.issues:
        writer.writerow(
            [
                "quality_issue",
                sanitize_csv_text(issue.code),
                str(issue.count),
                sanitize_csv_text(f"[{issue.severity}] {issue.message}"),
            ]
        )
    return buf.getvalue()


def export_anomalies_csv(
    report: AnomalyDetectionReport,
    *,
    max_rows: int = 50000,
    run_id: str | None = None,
    provenance: ProvenanceMetadata | None = None,
    licenses: Sequence[LicenseMetadata] = (),
) -> str:
    """Export statistical anomaly flags and explanations to CSV."""
    if len(report.anomalies) > max_rows:
        raise ValidationInputError(
            f"Anomaly export has {len(report.anomalies)} rows, "
            f"exceeding max_export_rows={max_rows}."
        )
    buf = io.StringIO()
    _write_provenance_comments(
        buf,
        dataset="anomalies",
        generated_at_utc=datetime.now(UTC),
        sensor_id=report.sensor_id,
        run_id=run_id,
        provenance=provenance,
        licenses=licenses,
    )
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(
        [
            "timestamp_utc",
            "timestamp_display",
            "display_timezone",
            "method",
            "original_value",
            "raw_unit",
            "normalized_value",
            "normalized_unit",
            "score",
            "threshold",
            "direction",
            "classification",
            "explanation",
        ]
    )
    for rec in report.anomalies:
        writer.writerow(
            [
                _format_dt(rec.timestamp_utc),
                sanitize_csv_text(rec.timestamp_display),
                sanitize_csv_text(rec.display_timezone),
                sanitize_csv_text(rec.method),
                _format_num(rec.original_value),
                sanitize_csv_text(rec.raw_unit),
                _format_num(rec.normalized_value),
                sanitize_csv_text(rec.normalized_unit),
                _format_num(rec.score),
                _format_num(rec.threshold),
                sanitize_csv_text(rec.direction),
                sanitize_csv_text(rec.classification),
                sanitize_csv_text(rec.explanation),
            ]
        )
    return buf.getvalue()


def export_analytics_csv(
    report: HistoricalAnalyticsReport,
    *,
    max_rows: int = 50000,
    run_id: str | None = None,
    provenance: ProvenanceMetadata | None = None,
    licenses: Sequence[LicenseMetadata] = (),
) -> str:
    """Export aggregated historical time-series buckets and units to CSV."""
    if len(report.series) > max_rows:
        raise ValidationInputError(
            f"Analytics export has {len(report.series)} rows, exceeding max_export_rows={max_rows}."
        )
    buf = io.StringIO()
    _write_provenance_comments(
        buf,
        dataset="analytics",
        generated_at_utc=datetime.now(UTC),
        sensor_id=report.sensor_id,
        run_id=run_id,
        provenance=provenance,
        licenses=licenses,
    )
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(
        [
            "bucket_start_utc",
            "bucket_start_display",
            "bucket_label",
            "granularity",
            "display_timezone",
            "unit",
            "count",
            "missing_count",
            "valid_zero_count",
            "min",
            "max",
            "mean",
            "median",
            "std",
        ]
    )
    for bucket in report.series:
        writer.writerow(
            [
                _format_dt(bucket.bucket_start_utc),
                sanitize_csv_text(bucket.bucket_start_display),
                sanitize_csv_text(bucket.bucket_label),
                sanitize_csv_text(report.granularity),
                sanitize_csv_text(report.display_timezone),
                sanitize_csv_text(report.unit),
                str(bucket.count),
                str(bucket.missing_count),
                str(bucket.valid_zero_count),
                _format_num(bucket.min),
                _format_num(bucket.max),
                _format_num(bucket.mean),
                _format_num(bucket.median),
                _format_num(bucket.std),
            ]
        )
    return buf.getvalue()


def export_run_metadata_csv(run: ResearchRunRecord) -> str:
    """Export reproducible research run configuration, provenance, and summary ledger."""
    buf = io.StringIO()
    _write_provenance_comments(
        buf,
        dataset="run_metadata",
        generated_at_utc=datetime.now(UTC),
        sensor_id=run.sensor_id,
        run_id=run.id,
        provenance=run.provenance,
        licenses=run.licenses,
    )
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(["field", "value"])
    rows = [
        ("run_id", run.id),
        ("workspace_id", run.workspace_id or ""),
        ("workspace_name", sanitize_csv_text(run.workspace_name_snapshot)),
        ("location_id", str(run.location_id)),
        ("location_name", sanitize_csv_text(run.location_name)),
        ("sensor_id", str(run.sensor_id)),
        ("parameter_name", sanitize_csv_text(run.parameter_name)),
        ("units", sanitize_csv_text(run.units)),
        ("data_granularity", run.data_granularity),
        ("datetime_from_utc", _format_dt(run.datetime_from_utc)),
        ("datetime_to_utc", _format_dt(run.datetime_to_utc)),
        ("date_from", run.date_from.isoformat() if run.date_from else ""),
        ("date_to", run.date_to.isoformat() if run.date_to else ""),
        ("display_timezone", run.display_timezone),
        ("source_mode", run.source_mode),
        ("data_source_used", run.data_source_used or ""),
        ("ingestion_run_id", run.ingestion_run_id or ""),
        ("records_evaluated", str(run.records_evaluated)),
        ("status", run.status),
        ("error_message", sanitize_csv_text(run.error_message)),
        ("executed_at_utc", _format_dt(run.executed_at_utc)),
        (
            "quality_overall_score",
            _format_num(run.quality_result.overall_score if run.quality_result else None),
        ),
        (
            "anomalies_flagged_count",
            str(len(run.anomaly_result.anomalies)) if run.anomaly_result else "",
        ),
        (
            "analytics_mean",
            _format_num(run.analytics_result.distribution.mean if run.analytics_result else None),
        ),
        (
            "analytics_trend_direction",
            run.analytics_result.trend.direction if run.analytics_result else "",
        ),
    ]
    for field, val in rows:
        writer.writerow([field, val])
    return buf.getvalue()
