"""Database repository for ResearchWorkspaceModel and ResearchRunModel."""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from datetime import UTC, date, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.analytics.schemas import AnalyticsConfig, HistoricalAnalyticsReport
from app.anomalies.schemas import AnomalyConfig, AnomalyDetectionReport
from app.core.database import (
    ResearchRunMeasurementModel,
    ResearchRunModel,
    ResearchWorkspaceModel,
)
from app.ingestion.schemas import LicenseMetadata, ProvenanceMetadata
from app.quality.schemas import QualityAuditReport, QualityConfig
from app.workspace.schemas import (
    ResearchRunRecord,
    WorkspaceCreate,
    WorkspaceRecord,
    WorkspaceUpdate,
    _validate_window_fields,
)


def _as_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def _parse_date(raw: str | None) -> date | None:
    if not raw:
        return None
    return date.fromisoformat(raw)


def _workspace_from_row(row: ResearchWorkspaceModel) -> WorkspaceRecord:
    return WorkspaceRecord(
        id=row.id,
        name=row.name,
        description=row.description,
        location_id=row.location_id,
        location_name=row.location_name,
        sensor_id=row.sensor_id,
        parameter_name=row.parameter_name,
        parameter_display_name=row.parameter_display_name,
        units=row.units,
        data_granularity=row.data_granularity,  # type: ignore[arg-type]
        datetime_from_utc=_as_utc(row.datetime_from_utc),
        datetime_to_utc=_as_utc(row.datetime_to_utc),
        date_from=_parse_date(row.date_from),
        date_to=_parse_date(row.date_to),
        display_timezone=row.display_timezone,  # type: ignore[arg-type]
        source_mode=row.source_mode,  # type: ignore[arg-type]
        quality_config=QualityConfig.model_validate(row.quality_config_json or {}),
        anomaly_config=AnomalyConfig.model_validate(row.anomaly_config_json or {}),
        analytics_config=AnalyticsConfig.model_validate(row.analytics_config_json or {}),
        notes=row.notes,
        created_at_utc=_as_utc(row.created_at_utc) or datetime.now(UTC),
        updated_at_utc=_as_utc(row.updated_at_utc) or datetime.now(UTC),
    )


def _run_from_row(row: ResearchRunModel) -> ResearchRunRecord:
    return ResearchRunRecord(
        id=row.id,
        workspace_id=row.workspace_id,
        workspace_name_snapshot=row.workspace_name_snapshot,
        location_id=row.location_id,
        location_name=row.location_name,
        sensor_id=row.sensor_id,
        parameter_name=row.parameter_name,
        units=row.units,
        data_granularity=row.data_granularity,  # type: ignore[arg-type]
        datetime_from_utc=_as_utc(row.datetime_from_utc),
        datetime_to_utc=_as_utc(row.datetime_to_utc),
        date_from=_parse_date(row.date_from),
        date_to=_parse_date(row.date_to),
        display_timezone=row.display_timezone,  # type: ignore[arg-type]
        source_mode=row.source_mode,  # type: ignore[arg-type]
        data_source_used=row.data_source_used,  # type: ignore[arg-type]
        ingestion_run_id=row.ingestion_run_id,
        records_evaluated=row.records_evaluated,
        status=row.status,  # type: ignore[arg-type]
        error_message=row.error_message,
        quality_config=QualityConfig.model_validate(row.quality_config_json or {}),
        quality_result=(
            QualityAuditReport.model_validate(row.quality_result_json)
            if row.quality_result_json
            else None
        ),
        anomaly_config=AnomalyConfig.model_validate(row.anomaly_config_json or {}),
        anomaly_result=(
            AnomalyDetectionReport.model_validate(row.anomaly_result_json)
            if row.anomaly_result_json
            else None
        ),
        analytics_config=AnalyticsConfig.model_validate(row.analytics_config_json or {}),
        analytics_result=(
            HistoricalAnalyticsReport.model_validate(row.analytics_result_json)
            if row.analytics_result_json
            else None
        ),
        provenance=(
            ProvenanceMetadata.model_validate(row.provenance_json) if row.provenance_json else None
        ),
        licenses=[LicenseMetadata.model_validate(item) for item in (row.licenses_json or [])],
        executed_at_utc=_as_utc(row.executed_at_utc) or datetime.now(UTC),
    )


class WorkspaceRepository:
    """CRUD and run-history repository for reproducible research."""

    def __init__(self, session_factory: sessionmaker[Session]) -> None:
        self._session_factory = session_factory

    def create_workspace(self, payload: WorkspaceCreate) -> WorkspaceRecord:
        """Persist a new ResearchWorkspaceModel."""
        now = datetime.now(UTC)
        row = ResearchWorkspaceModel(
            id=str(uuid.uuid4()),
            name=payload.name.strip(),
            description=payload.description,
            location_id=payload.location_id,
            location_name=payload.location_name,
            sensor_id=payload.sensor_id,
            parameter_name=payload.parameter_name,
            parameter_display_name=payload.parameter_display_name,
            units=payload.units,
            data_granularity=payload.data_granularity,
            datetime_from_utc=_as_utc(payload.datetime_from_utc),
            datetime_to_utc=_as_utc(payload.datetime_to_utc),
            date_from=payload.date_from.isoformat() if payload.date_from else None,
            date_to=payload.date_to.isoformat() if payload.date_to else None,
            display_timezone=payload.display_timezone,
            source_mode=payload.source_mode,
            quality_config_json=payload.quality_config.model_dump(mode="json"),
            anomaly_config_json=payload.anomaly_config.model_dump(mode="json"),
            analytics_config_json=payload.analytics_config.model_dump(mode="json"),
            notes=payload.notes,
            created_at_utc=now,
            updated_at_utc=now,
        )
        with self._session_factory() as session:
            session.add(row)
            session.commit()
            session.refresh(row)
            return _workspace_from_row(row)

    def list_workspaces(self, *, limit: int = 100) -> list[WorkspaceRecord]:
        """List saved workspaces ordered by most recently updated."""
        with self._session_factory() as session:
            rows = session.scalars(
                select(ResearchWorkspaceModel)
                .order_by(ResearchWorkspaceModel.updated_at_utc.desc())
                .limit(limit)
            ).all()
            return [_workspace_from_row(r) for r in rows]

    def get_workspace(self, workspace_id: str) -> WorkspaceRecord | None:
        """Return a single workspace by ID or None."""
        with self._session_factory() as session:
            row = session.get(ResearchWorkspaceModel, workspace_id)
            return _workspace_from_row(row) if row is not None else None

    def update_workspace(
        self, workspace_id: str, payload: WorkspaceUpdate
    ) -> WorkspaceRecord | None:
        """Update fields on an existing workspace and validate resulting date window."""
        with self._session_factory() as session:
            row = session.get(ResearchWorkspaceModel, workspace_id)
            if row is None:
                return None

            updates = payload.model_dump(exclude_unset=True)
            if "name" in updates and updates["name"] is not None:
                row.name = updates["name"].strip()
            for scalar in (
                "description",
                "location_id",
                "location_name",
                "sensor_id",
                "parameter_name",
                "parameter_display_name",
                "units",
                "data_granularity",
                "display_timezone",
                "source_mode",
                "notes",
            ):
                if scalar in updates:
                    setattr(row, scalar, updates[scalar])

            if "datetime_from_utc" in updates:
                row.datetime_from_utc = _as_utc(updates["datetime_from_utc"])
            if "datetime_to_utc" in updates:
                row.datetime_to_utc = _as_utc(updates["datetime_to_utc"])
            if "date_from" in updates:
                row.date_from = updates["date_from"].isoformat() if updates["date_from"] else None
            if "date_to" in updates:
                row.date_to = updates["date_to"].isoformat() if updates["date_to"] else None

            if "quality_config" in updates and payload.quality_config is not None:
                row.quality_config_json = payload.quality_config.model_dump(mode="json")
            if "anomaly_config" in updates and payload.anomaly_config is not None:
                row.anomaly_config_json = payload.anomaly_config.model_dump(mode="json")
            if "analytics_config" in updates and payload.analytics_config is not None:
                row.analytics_config_json = payload.analytics_config.model_dump(mode="json")

            _validate_window_fields(
                row.data_granularity,
                _as_utc(row.datetime_from_utc),
                _as_utc(row.datetime_to_utc),
                _parse_date(row.date_from),
                _parse_date(row.date_to),
            )

            row.updated_at_utc = datetime.now(UTC)
            session.commit()
            session.refresh(row)
            return _workspace_from_row(row)

    def delete_workspace(self, workspace_id: str) -> bool:
        """Delete a workspace (historical runs remain with workspace_id=NULL)."""
        with self._session_factory() as session:
            row = session.get(ResearchWorkspaceModel, workspace_id)
            if row is None:
                return False
            session.delete(row)
            session.commit()
            return True

    def save_run(
        self,
        run: ResearchRunRecord,
        *,
        manifest_entries: Sequence[tuple[int, str]] | None = None,
    ) -> ResearchRunRecord:
        """Persist an immutable ResearchRunModel snapshot and its measurement manifest."""
        row = ResearchRunModel(
            id=run.id,
            workspace_id=run.workspace_id,
            workspace_name_snapshot=run.workspace_name_snapshot,
            location_id=run.location_id,
            location_name=run.location_name,
            sensor_id=run.sensor_id,
            parameter_name=run.parameter_name,
            units=run.units,
            data_granularity=run.data_granularity,
            datetime_from_utc=_as_utc(run.datetime_from_utc),
            datetime_to_utc=_as_utc(run.datetime_to_utc),
            date_from=run.date_from.isoformat() if run.date_from else None,
            date_to=run.date_to.isoformat() if run.date_to else None,
            display_timezone=run.display_timezone,
            source_mode=run.source_mode,
            data_source_used=run.data_source_used,
            ingestion_run_id=run.ingestion_run_id,
            records_evaluated=run.records_evaluated,
            status=run.status,
            error_message=run.error_message,
            quality_config_json=run.quality_config.model_dump(mode="json"),
            quality_result_json=(
                run.quality_result.model_dump(mode="json") if run.quality_result else None
            ),
            anomaly_config_json=run.anomaly_config.model_dump(mode="json"),
            anomaly_result_json=(
                run.anomaly_result.model_dump(mode="json") if run.anomaly_result else None
            ),
            analytics_config_json=run.analytics_config.model_dump(mode="json"),
            analytics_result_json=(
                run.analytics_result.model_dump(mode="json") if run.analytics_result else None
            ),
            provenance_json=run.provenance.model_dump(mode="json") if run.provenance else None,
            licenses_json=[lic.model_dump(mode="json") for lic in run.licenses],
            executed_at_utc=_as_utc(run.executed_at_utc) or datetime.now(UTC),
        )
        with self._session_factory() as session:
            session.add(row)
            session.flush()
            if manifest_entries:
                session.add_all(
                    [
                        ResearchRunMeasurementModel(
                            research_run_id=run.id,
                            measurement_id=meas_id,
                            record_fingerprint=fp,
                            seq_idx=idx,
                        )
                        for idx, (meas_id, fp) in enumerate(manifest_entries)
                    ]
                )
            session.commit()
            session.refresh(row)
            return _run_from_row(row)

    def list_runs(
        self,
        *,
        workspace_id: str | None = None,
        sensor_id: int | None = None,
        limit: int = 100,
    ) -> list[ResearchRunRecord]:
        """List historical research runs ordered newest-first."""
        with self._session_factory() as session:
            stmt = select(ResearchRunModel)
            if workspace_id is not None:
                stmt = stmt.where(ResearchRunModel.workspace_id == workspace_id)
            if sensor_id is not None:
                stmt = stmt.where(ResearchRunModel.sensor_id == sensor_id)
            stmt = stmt.order_by(ResearchRunModel.executed_at_utc.desc()).limit(limit)
            rows = session.scalars(stmt).all()
            return [_run_from_row(r) for r in rows]

    def get_run(self, run_id: str) -> ResearchRunRecord | None:
        """Retrieve a single immutable research run snapshot by ID."""
        with self._session_factory() as session:
            row = session.get(ResearchRunModel, run_id)
            return _run_from_row(row) if row is not None else None
