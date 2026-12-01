"""Persistence repository for locations, sensors, ingestion runs, and measurements."""

from __future__ import annotations

import hashlib
import json
import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, time
from typing import Literal

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.core.database import (
    IngestionRunModel,
    LocationModel,
    MeasurementModel,
    ResearchRunMeasurementModel,
    SensorModel,
)
from app.ingestion.schemas import (
    NormalizedLocation,
    NormalizedMeasurement,
    NormalizedSensorSummary,
    ProvenanceMetadata,
)


def _as_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def build_measurement_fingerprint(
    *,
    sensor_id: int,
    data_granularity: str,
    record: NormalizedMeasurement,
) -> str:
    """Compute a deterministic SHA-256 fingerprint for measurement deduplication."""
    payload = {
        "sensor_id": sensor_id,
        "granularity": data_granularity,
        "period_label": record.period_label,
        "interval": record.interval,
        "datetime_from_utc": (
            record.datetime_from_utc.astimezone(UTC).isoformat()
            if record.datetime_from_utc
            else None
        ),
        "datetime_to_utc": (
            record.datetime_to_utc.astimezone(UTC).isoformat() if record.datetime_to_utc else None
        ),
        "datetime_from_local": record.datetime_from_local,
        "parameter_name": record.parameter_name,
        "raw_value": record.raw_value,
        "raw_unit": record.raw_unit,
        "is_missing": record.is_missing,
    }
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


@dataclass(slots=True)
class IngestionPersistenceResult:
    """Summary of persisted ingestion batch."""

    run_id: str
    sensor_id: int
    records_received: int
    records_inserted: int
    records_deduplicated: int


@dataclass(slots=True)
class SnapshotLoadResult:
    """Immutable snapshot measurement load result for a reproducible research run."""

    measurements: list[NormalizedMeasurement]
    integrity_status: Literal["complete", "partial_missing", "unavailable", "legacy_unpinned"]
    expected_count: int
    available_count: int
    missing_deleted_count: int


class MeasurementRepository:
    """Database repository abstracting SQLite/PostgreSQL persistence and deduplication."""

    def __init__(self, session_factory: sessionmaker[Session]) -> None:
        self._session_factory = session_factory

    def upsert_location(self, location: NormalizedLocation) -> None:
        """Insert or update location and its attached sensor summaries."""
        with self._session_factory() as session:
            existing = session.get(LocationModel, location.id)
            if existing is None:
                existing = LocationModel(id=location.id, name=location.name)
                session.add(existing)

            existing.name = location.name
            existing.locality = location.locality
            existing.timezone = location.timezone
            existing.country_code = location.country.code if location.country else None
            existing.country_name = location.country.name if location.country else None
            existing.owner_name = location.owner.name if location.owner else None
            existing.provider_name = location.provider.name if location.provider else None
            existing.is_mobile = location.is_mobile
            existing.is_monitor = location.is_monitor
            existing.latitude = location.coordinates.latitude if location.coordinates else None
            existing.longitude = location.coordinates.longitude if location.coordinates else None
            existing.license_ids_json = list(location.license_ids)
            existing.datetime_first_utc = location.datetime_first_utc
            existing.datetime_last_utc = location.datetime_last_utc

            for sensor in location.sensors:
                self._upsert_sensor_in_session(session, sensor, location_id=location.id)
            session.commit()

    def upsert_sensor(
        self, sensor: NormalizedSensorSummary, *, location_id: int | None = None
    ) -> None:
        """Insert or update a single sensor record."""
        with self._session_factory() as session:
            self._upsert_sensor_in_session(session, sensor, location_id=location_id)
            session.commit()

    @staticmethod
    def _upsert_sensor_in_session(
        session: Session,
        sensor: NormalizedSensorSummary,
        *,
        location_id: int | None = None,
    ) -> None:
        existing = session.get(SensorModel, sensor.id)
        if existing is None:
            existing = SensorModel(
                id=sensor.id,
                location_id=location_id,
                name=sensor.name,
                parameter_name=sensor.parameter_name,
                units=sensor.units,
            )
            session.add(existing)
        if location_id is not None:
            existing.location_id = location_id
        existing.name = sensor.name
        existing.parameter_id = sensor.parameter_id
        existing.parameter_name = sensor.parameter_name
        existing.parameter_display_name = sensor.parameter_display_name
        existing.units = sensor.units
        existing.datetime_first_utc = sensor.datetime_first_utc
        existing.datetime_last_utc = sensor.datetime_last_utc

    def save_measurements(
        self,
        *,
        sensor_id: int,
        data_granularity: str,
        measurements: Sequence[NormalizedMeasurement],
        provenance: ProvenanceMetadata,
    ) -> IngestionPersistenceResult:
        """Persist measurements with provenance while deduplicating repeated records."""
        run_id = str(uuid.uuid4())
        with self._session_factory() as session:
            # Compute fingerprints and deduplicate within both incoming batch and existing DB rows
            candidate_pairs: list[tuple[str, NormalizedMeasurement]] = []
            batch_seen: set[str] = set()
            for item in measurements:
                fp = build_measurement_fingerprint(
                    sensor_id=sensor_id,
                    data_granularity=data_granularity,
                    record=item,
                )
                if fp in batch_seen:
                    continue
                batch_seen.add(fp)
                candidate_pairs.append((fp, item))

            existing_fps: set[str] = set()
            if candidate_pairs:
                fps = [fp for fp, _ in candidate_pairs]
                # Query in chunks to respect SQLite bind-parameter limits (999)
                for start in range(0, len(fps), 500):
                    chunk = fps[start : start + 500]
                    rows = session.scalars(
                        select(MeasurementModel.record_fingerprint).where(
                            MeasurementModel.sensor_id == sensor_id,
                            MeasurementModel.record_fingerprint.in_(chunk),
                        )
                    ).all()
                    existing_fps.update(rows)

            to_insert: list[MeasurementModel] = []
            for fp, item in candidate_pairs:
                if fp in existing_fps:
                    continue
                to_insert.append(
                    MeasurementModel(
                        sensor_id=sensor_id,
                        ingestion_run_id=run_id,
                        data_granularity=data_granularity,
                        period_label=item.period_label,
                        interval_str=item.interval,
                        datetime_from_utc=item.datetime_from_utc,
                        datetime_to_utc=item.datetime_to_utc,
                        datetime_from_local=item.datetime_from_local,
                        datetime_to_local=item.datetime_to_local,
                        parameter_id=item.parameter_id,
                        parameter_name=item.parameter_name,
                        parameter_display_name=item.parameter_display_name,
                        raw_value=item.raw_value,
                        raw_unit=item.raw_unit,
                        normalized_value=item.normalized_value,
                        normalized_unit=item.normalized_unit,
                        unit_conversion_note=item.unit_conversion_note,
                        is_missing=item.is_missing,
                        is_zero=item.is_zero,
                        quality_flags_json=list(item.quality_flags),
                        record_fingerprint=fp,
                    )
                )

            received = len(measurements)
            inserted = len(to_insert)
            deduplicated = received - inserted

            run_row = IngestionRunModel(
                id=run_id,
                sensor_id=sensor_id,
                data_granularity=data_granularity,
                endpoint=provenance.endpoint,
                query_params_json=provenance.query_params,
                retrieved_at_utc=provenance.retrieved_at_utc,
                sdk_version=provenance.sdk_version,
                cache_hit=provenance.cache_hit,
                records_received=received,
                records_inserted=inserted,
                records_deduplicated=deduplicated,
                licenses_json=[lic.model_dump(mode="json") for lic in provenance.licenses],
                non_affiliation_notice=provenance.non_affiliation_notice,
            )
            session.add(run_row)
            if to_insert:
                session.add_all(to_insert)
            session.commit()

            return IngestionPersistenceResult(
                run_id=run_id,
                sensor_id=sensor_id,
                records_received=received,
                records_inserted=inserted,
                records_deduplicated=deduplicated,
            )

    @staticmethod
    def _row_to_normalized(row: MeasurementModel) -> NormalizedMeasurement:
        return NormalizedMeasurement(
            period_label=row.period_label,
            interval=row.interval_str,
            datetime_from_utc=_as_utc(row.datetime_from_utc),
            datetime_to_utc=_as_utc(row.datetime_to_utc),
            datetime_from_local=row.datetime_from_local,
            datetime_to_local=row.datetime_to_local,
            parameter_id=row.parameter_id,
            parameter_name=row.parameter_name,
            parameter_display_name=row.parameter_display_name,
            raw_value=row.raw_value,
            raw_unit=row.raw_unit,
            normalized_value=row.normalized_value,
            normalized_unit=row.normalized_unit,
            unit_conversion_note=row.unit_conversion_note,
            is_missing=row.is_missing,
            is_zero=row.is_zero,
            quality_flags=list(row.quality_flags_json or []),
            coverage=None,
            summary=None,
        )

    def load_measurements(
        self,
        *,
        sensor_id: int,
        data_granularity: str | None = None,
        datetime_from_utc: datetime | None = None,
        datetime_to_utc: datetime | None = None,
        date_from: date | None = None,
        date_to: date | None = None,
    ) -> list[NormalizedMeasurement]:
        """Load persisted normalized measurements ordered chronologically."""
        eff_from = _as_utc(datetime_from_utc)
        eff_to = _as_utc(datetime_to_utc)
        if eff_from is None and date_from is not None:
            eff_from = datetime.combine(date_from, time.min, tzinfo=UTC)
        if eff_to is None and date_to is not None:
            eff_to = datetime.combine(date_to, time.max, tzinfo=UTC)

        with self._session_factory() as session:
            stmt = select(MeasurementModel).where(MeasurementModel.sensor_id == sensor_id)
            if data_granularity is not None:
                stmt = stmt.where(MeasurementModel.data_granularity == data_granularity)
            if eff_from is not None:
                stmt = stmt.where(MeasurementModel.datetime_from_utc >= eff_from)
            if eff_to is not None:
                stmt = stmt.where(MeasurementModel.datetime_from_utc <= eff_to)
            stmt = stmt.order_by(
                MeasurementModel.datetime_from_utc.asc(), MeasurementModel.id.asc()
            )

            rows = session.scalars(stmt).all()
            return [self._row_to_normalized(row) for row in rows]

    def resolve_manifest_entries(
        self,
        *,
        sensor_id: int,
        data_granularity: str,
        measurements: Sequence[NormalizedMeasurement],
    ) -> list[tuple[int, str]]:
        """Resolve ordered `(measurement_id, record_fingerprint)` pairs for a run manifest."""
        ordered_fps = [
            build_measurement_fingerprint(
                sensor_id=sensor_id,
                data_granularity=data_granularity,
                record=item,
            )
            for item in measurements
        ]
        if not ordered_fps:
            return []

        unique_fps = list(dict.fromkeys(ordered_fps))
        fp_to_id: dict[str, int] = {}
        with self._session_factory() as session:
            for start in range(0, len(unique_fps), 500):
                chunk = unique_fps[start : start + 500]
                rows = session.execute(
                    select(MeasurementModel.id, MeasurementModel.record_fingerprint).where(
                        MeasurementModel.sensor_id == sensor_id,
                        MeasurementModel.record_fingerprint.in_(chunk),
                    )
                ).all()
                for meas_id, fp in rows:
                    fp_to_id[fp] = int(meas_id)

        entries: list[tuple[int, str]] = []
        for fp in unique_fps:
            if fp in fp_to_id:
                entries.append((fp_to_id[fp], fp))
        return entries

    def load_snapshot_measurements(self, run_id: str) -> SnapshotLoadResult:
        """Load the exact pinned measurement snapshot for a ResearchRunModel."""
        with self._session_factory() as session:
            rows = session.execute(
                select(ResearchRunMeasurementModel, MeasurementModel)
                .outerjoin(
                    MeasurementModel,
                    ResearchRunMeasurementModel.measurement_id == MeasurementModel.id,
                )
                .where(ResearchRunMeasurementModel.research_run_id == run_id)
                .order_by(ResearchRunMeasurementModel.seq_idx.asc())
            ).all()

            if not rows:
                return SnapshotLoadResult(
                    measurements=[],
                    integrity_status="legacy_unpinned",
                    expected_count=0,
                    available_count=0,
                    missing_deleted_count=0,
                )

            loaded: list[NormalizedMeasurement] = []
            missing_deleted = 0
            for manifest_row, meas_row in rows:
                if (
                    meas_row is None
                    or meas_row.record_fingerprint != manifest_row.record_fingerprint
                ):
                    missing_deleted += 1
                    continue
                loaded.append(self._row_to_normalized(meas_row))

            expected = len(rows)
            available = len(loaded)
            if available == 0 and expected > 0:
                status: Literal["complete", "partial_missing", "unavailable", "legacy_unpinned"] = (
                    "unavailable"
                )
            elif missing_deleted > 0:
                status = "partial_missing"
            else:
                status = "complete"

            return SnapshotLoadResult(
                measurements=loaded,
                integrity_status=status,
                expected_count=expected,
                available_count=available,
                missing_deleted_count=missing_deleted,
            )

    def get_latest_ingestion_run(self, sensor_id: int) -> dict[str, object] | None:
        """Return metadata for the most recent persisted ingestion run of a sensor."""
        with self._session_factory() as session:
            row = session.scalars(
                select(IngestionRunModel)
                .where(IngestionRunModel.sensor_id == sensor_id)
                .order_by(IngestionRunModel.retrieved_at_utc.desc())
                .limit(1)
            ).first()
            if row is None:
                return None
            return {
                "run_id": row.id,
                "sensor_id": row.sensor_id,
                "data_granularity": row.data_granularity,
                "endpoint": row.endpoint,
                "retrieved_at_utc": _as_utc(row.retrieved_at_utc),
                "records_received": row.records_received,
                "records_inserted": row.records_inserted,
                "records_deduplicated": row.records_deduplicated,
                "licenses": row.licenses_json,
            }
