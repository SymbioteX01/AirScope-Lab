"""Service layer for reproducible research run execution and run comparison."""

from __future__ import annotations

import logging
import uuid
from datetime import UTC, datetime

from app.analytics.engine import analyze_history
from app.analytics.schemas import AnalyticsConfig, HistoricalAnalyticsReport
from app.anomalies.detector import detect_anomalies
from app.anomalies.schemas import AnomalyConfig, AnomalyDetectionReport
from app.core.exceptions import AirScopeError, ResourceNotFoundError
from app.core.logging import redact_sensitive_text
from app.ingestion.client import OpenAQAdapter
from app.ingestion.repository import MeasurementRepository
from app.ingestion.schemas import LicenseMetadata, NormalizedMeasurement, ProvenanceMetadata
from app.quality.auditor import audit_measurements
from app.quality.schemas import QualityAuditReport
from app.workspace.repository import WorkspaceRepository
from app.workspace.schemas import (
    ResearchRunRecord,
    RunComparisonDiffItem,
    RunComparisonResult,
    RunExecuteRequest,
    WorkspaceRecord,
)

logger = logging.getLogger("airscope.workspace")


class ResearchWorkspaceService:
    """Orchestrates reproducible research execution, provenance capture, and run comparison."""

    def __init__(
        self,
        *,
        workspace_repo: WorkspaceRepository,
        measurement_repo: MeasurementRepository,
        adapter: OpenAQAdapter,
    ) -> None:
        self.workspace_repo = workspace_repo
        self.measurement_repo = measurement_repo
        self.adapter = adapter

    def execute_from_workspace(
        self,
        workspace_id: str,
        *,
        limit: int = 500,
        max_pages: int = 1,
    ) -> ResearchRunRecord:
        """Load a saved workspace and execute a reproducible research run."""
        ws = self.workspace_repo.get_workspace(workspace_id)
        if ws is None:
            raise ResourceNotFoundError(f"Workspace '{workspace_id}' not found.")

        req = RunExecuteRequest(
            workspace_id=ws.id,
            location_id=ws.location_id,
            location_name=ws.location_name,
            sensor_id=ws.sensor_id,
            parameter_name=ws.parameter_name,
            units=ws.units,
            data_granularity=ws.data_granularity,
            datetime_from_utc=ws.datetime_from_utc,
            datetime_to_utc=ws.datetime_to_utc,
            date_from=ws.date_from,
            date_to=ws.date_to,
            display_timezone=ws.display_timezone,
            source_mode=ws.source_mode,
            quality_config=ws.quality_config,
            anomaly_config=ws.anomaly_config,
            analytics_config=ws.analytics_config,
            limit=limit,
            max_pages=max_pages,
        )
        return self.execute_run(req, workspace_snapshot=ws)

    def execute_run(
        self,
        req: RunExecuteRequest,
        *,
        workspace_snapshot: WorkspaceRecord | None = None,
    ) -> ResearchRunRecord:
        """Execute ingestion/load + quality + anomalies + analytics and persist immutable run."""
        executed_at = datetime.now(UTC)
        run_id = str(uuid.uuid4())
        ws_name = workspace_snapshot.name if workspace_snapshot else None

        anomaly_cfg = AnomalyConfig(
            **{**req.anomaly_config.model_dump(), "display_timezone": req.display_timezone}
        )
        analytics_cfg = AnalyticsConfig(
            **{**req.analytics_config.model_dump(), "display_timezone": req.display_timezone}
        )

        records: list[NormalizedMeasurement] = []
        data_source_used: str | None = None
        ingestion_run_id: str | None = None
        provenance: ProvenanceMetadata | None = None
        licenses: list[LicenseMetadata] = []
        errors: list[str] = []

        # 1. Resolve measurements cleanly; capture deleted/unavailable sensor failures gracefully
        try:
            if req.source_mode in ("auto", "stored"):
                stored = self.measurement_repo.load_measurements(
                    sensor_id=req.sensor_id,
                    data_granularity=req.data_granularity,
                    datetime_from_utc=req.datetime_from_utc,
                    datetime_to_utc=req.datetime_to_utc,
                    date_from=req.date_from,
                    date_to=req.date_to,
                )
                if stored or req.source_mode == "stored":
                    records = stored
                    data_source_used = "stored"
                    latest_ing = self.measurement_repo.get_latest_ingestion_run(req.sensor_id)
                    if latest_ing is not None:
                        ingestion_run_id = str(latest_ing.get("run_id"))
                        licenses = [
                            LicenseMetadata.model_validate(item)
                            for item in (latest_ing.get("licenses") or [])
                            if isinstance(item, dict)
                        ]

            if data_source_used is None:
                res = self.adapter.list_measurements(
                    sensor_id=req.sensor_id,
                    data=req.data_granularity,
                    datetime_from=req.datetime_from_utc,
                    datetime_to=req.datetime_to_utc,
                    date_from=req.date_from,
                    date_to=req.date_to,
                    limit=req.limit,
                    max_pages=req.max_pages,
                )
                records = res.items
                data_source_used = "live"
                provenance = res.provenance
                licenses = list(res.provenance.licenses)
                persisted = self.measurement_repo.save_measurements(
                    sensor_id=req.sensor_id,
                    data_granularity=req.data_granularity,
                    measurements=records,
                    provenance=res.provenance,
                )
                ingestion_run_id = persisted.run_id
        except AirScopeError as exc:
            logger.warning("Research run %s data fetch failed: %s", run_id, exc.error_code)
            failed_run = ResearchRunRecord(
                id=run_id,
                workspace_id=req.workspace_id,
                workspace_name_snapshot=ws_name,
                location_id=req.location_id,
                location_name=req.location_name,
                sensor_id=req.sensor_id,
                parameter_name=req.parameter_name,
                units=req.units,
                data_granularity=req.data_granularity,
                datetime_from_utc=req.datetime_from_utc,
                datetime_to_utc=req.datetime_to_utc,
                date_from=req.date_from,
                date_to=req.date_to,
                display_timezone=req.display_timezone,
                source_mode=req.source_mode,
                data_source_used=None,
                ingestion_run_id=None,
                records_evaluated=0,
                status="failed",
                error_message=redact_sensitive_text(exc.message),
                quality_config=req.quality_config,
                anomaly_config=anomaly_cfg,
                analytics_config=analytics_cfg,
                executed_at_utc=executed_at,
            )
            return self.workspace_repo.save_run(failed_run)

        # 2. Run analytical modules independently so partial failures preserve usable results
        quality_report: QualityAuditReport | None = None
        anomaly_report: AnomalyDetectionReport | None = None
        analytics_report: HistoricalAnalyticsReport | None = None

        try:
            quality_report = audit_measurements(
                records,
                sensor_id=req.sensor_id,
                config=req.quality_config,
                window_start_utc=req.datetime_from_utc,
                window_end_utc=req.datetime_to_utc,
                reference_time_utc=executed_at,
            )
        except Exception as exc:
            errors.append(f"quality_error: {type(exc).__name__}")

        try:
            anomaly_report = detect_anomalies(
                records,
                sensor_id=req.sensor_id,
                config=anomaly_cfg,
            )
        except Exception as exc:
            errors.append(f"anomaly_error: {type(exc).__name__}")

        try:
            analytics_report = analyze_history(
                records,
                sensor_id=req.sensor_id,
                config=analytics_cfg,
                reference_time_utc=executed_at,
            )
        except Exception as exc:
            errors.append(f"analytics_error: {type(exc).__name__}")

        inferred_param = req.parameter_name or (
            quality_report.parameter_name if quality_report else None
        )
        inferred_unit = req.units or (analytics_report.unit if analytics_report else None)

        if errors and (
            quality_report is None and anomaly_report is None and analytics_report is None
        ):
            status = "failed"
        elif errors:
            status = "partial_success"
        else:
            status = "success"

        run_record = ResearchRunRecord(
            id=run_id,
            workspace_id=req.workspace_id,
            workspace_name_snapshot=ws_name,
            location_id=req.location_id,
            location_name=req.location_name,
            sensor_id=req.sensor_id,
            parameter_name=inferred_param,
            units=inferred_unit,
            data_granularity=req.data_granularity,
            datetime_from_utc=req.datetime_from_utc,
            datetime_to_utc=req.datetime_to_utc,
            date_from=req.date_from,
            date_to=req.date_to,
            display_timezone=req.display_timezone,
            source_mode=req.source_mode,
            data_source_used=data_source_used,  # type: ignore[arg-type]
            ingestion_run_id=ingestion_run_id,
            records_evaluated=len(records),
            status=status,
            error_message="; ".join(errors) if errors else None,
            quality_config=req.quality_config,
            quality_result=quality_report,
            anomaly_config=anomaly_cfg,
            anomaly_result=anomaly_report,
            analytics_config=analytics_cfg,
            analytics_result=analytics_report,
            provenance=provenance,
            licenses=licenses,
            executed_at_utc=executed_at,
        )
        manifest_entries = self.measurement_repo.resolve_manifest_entries(
            sensor_id=req.sensor_id,
            data_granularity=req.data_granularity,
            measurements=records,
        )
        return self.workspace_repo.save_run(run_record, manifest_entries=manifest_entries)

    def compare_runs(self, run_a_id: str, run_b_id: str) -> RunComparisonResult:
        """Compare configurations and summary metrics between two saved research runs."""
        run_a = self.workspace_repo.get_run(run_a_id)
        if run_a is None:
            raise ResourceNotFoundError(f"Research run '{run_a_id}' not found.")
        run_b = self.workspace_repo.get_run(run_b_id)
        if run_b is None:
            raise ResourceNotFoundError(f"Research run '{run_b_id}' not found.")

        config_fields = [
            ("sensor_id", run_a.sensor_id, run_b.sensor_id),
            ("data_granularity", run_a.data_granularity, run_b.data_granularity),
            ("display_timezone", run_a.display_timezone, run_b.display_timezone),
            ("source_mode", run_a.source_mode, run_b.source_mode),
            ("data_source_used", run_a.data_source_used, run_b.data_source_used),
            (
                "datetime_from_utc",
                run_a.datetime_from_utc.isoformat() if run_a.datetime_from_utc else None,
                run_b.datetime_from_utc.isoformat() if run_b.datetime_from_utc else None,
            ),
            (
                "datetime_to_utc",
                run_a.datetime_to_utc.isoformat() if run_a.datetime_to_utc else None,
                run_b.datetime_to_utc.isoformat() if run_b.datetime_to_utc else None,
            ),
            (
                "date_from",
                run_a.date_from.isoformat() if run_a.date_from else None,
                run_b.date_from.isoformat() if run_b.date_from else None,
            ),
            (
                "date_to",
                run_a.date_to.isoformat() if run_a.date_to else None,
                run_b.date_to.isoformat() if run_b.date_to else None,
            ),
            (
                "anomaly_methods",
                run_a.anomaly_config.methods,
                run_b.anomaly_config.methods,
            ),
            (
                "analytics_granularity",
                run_a.analytics_config.granularity,
                run_b.analytics_config.granularity,
            ),
        ]
        config_diffs = [
            RunComparisonDiffItem(field=name, run_a_value=a, run_b_value=b)
            for name, a, b in config_fields
            if a != b
        ]

        def _delta(a: float | int | None, b: float | int | None) -> float | None:
            if a is None or b is None:
                return None
            return round(float(b) - float(a), 4)

        metric_pairs: list[tuple[str, float | int | str | None, float | int | str | None]] = [
            ("records_evaluated", run_a.records_evaluated, run_b.records_evaluated),
            (
                "quality_overall_score",
                run_a.quality_result.overall_score if run_a.quality_result else None,
                run_b.quality_result.overall_score if run_b.quality_result else None,
            ),
            (
                "missing_value_percentage",
                run_a.quality_result.counts.missing_value_percentage
                if run_a.quality_result
                else None,
                run_b.quality_result.counts.missing_value_percentage
                if run_b.quality_result
                else None,
            ),
            (
                "valid_zero_count",
                run_a.quality_result.counts.valid_zero_count if run_a.quality_result else None,
                run_b.quality_result.counts.valid_zero_count if run_b.quality_result else None,
            ),
            (
                "anomalies_flagged_count",
                len(run_a.anomaly_result.anomalies) if run_a.anomaly_result else None,
                len(run_b.anomaly_result.anomalies) if run_b.anomaly_result else None,
            ),
            (
                "analytics_mean",
                run_a.analytics_result.distribution.mean if run_a.analytics_result else None,
                run_b.analytics_result.distribution.mean if run_b.analytics_result else None,
            ),
            (
                "analytics_median",
                run_a.analytics_result.distribution.median if run_a.analytics_result else None,
                run_b.analytics_result.distribution.median if run_b.analytics_result else None,
            ),
            (
                "trend_direction",
                run_a.analytics_result.trend.direction if run_a.analytics_result else None,
                run_b.analytics_result.trend.direction if run_b.analytics_result else None,
            ),
        ]
        metric_diffs: list[RunComparisonDiffItem] = []
        for field, val_a, val_b in metric_pairs:
            d = (
                _delta(val_a, val_b)
                if isinstance(val_a, (int, float)) and isinstance(val_b, (int, float))
                else None
            )
            metric_diffs.append(
                RunComparisonDiffItem(field=field, run_a_value=val_a, run_b_value=val_b, delta=d)
            )

        return RunComparisonResult(
            run_a_id=run_a_id,
            run_b_id=run_b_id,
            configuration_differences=config_diffs,
            metric_differences=metric_diffs,
            note=(
                "Comparison computed across immutable persisted run snapshots "
                "(delta = run_b - run_a)."
            ),
        )
