"""Unit tests for SQLite persistence, schema migrations, and ingestion deduplication."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path

from app.core.database import create_db_engine, create_session_factory, normalize_database_url
from app.core.migrations import get_applied_migrations, run_migrations
from app.ingestion.repository import MeasurementRepository
from app.ingestion.schemas import (
    LicenseMetadata,
    NormalizedCoordinates,
    NormalizedCountry,
    NormalizedLocation,
    NormalizedMeasurement,
    NormalizedSensorSummary,
    ProvenanceMetadata,
)


def _provenance(minutes_offset: int = 0) -> ProvenanceMetadata:
    return ProvenanceMetadata(
        sdk_version="1.2.0",
        retrieved_at_utc=datetime(2026, 11, 5, 0, minutes_offset, tzinfo=UTC),
        endpoint="/v3/sensors/501/hours",
        query_params={"sensor_id": 501, "data": "hours"},
        licenses=[LicenseMetadata(id=33, name="CC BY 4.0", attribution_required=True)],
    )


def _meas(dt: datetime, value: float | None) -> NormalizedMeasurement:
    return NormalizedMeasurement(
        period_label="1hour",
        interval="01:00:00",
        datetime_from_utc=dt,
        datetime_to_utc=dt + timedelta(hours=1),
        parameter_id=2,
        parameter_name="pm25",
        parameter_display_name="PM2.5",
        raw_value=value,
        raw_unit="µg/m³",
        normalized_value=value,
        normalized_unit="µg/m³",
        is_missing=value is None,
        is_zero=value == 0.0 if value is not None else False,
        quality_flags=["missing_value"] if value is None else [],
    )


def test_migrations_are_idempotent(tmp_path: Path) -> None:
    db_url = f"sqlite:///{tmp_path / 'migrations.db'}"
    engine = create_db_engine(db_url)
    try:
        first = run_migrations(engine)
        second = run_migrations(engine)
        applied = get_applied_migrations(engine)
        assert first == ["0001", "0002", "0003"]
        assert second == []
        assert len(applied) == 3
        assert [a["version"] for a in applied] == ["0001", "0002", "0003"]
    finally:
        engine.dispose()


def test_repository_persists_provenance_and_deduplicates_repeated_ingestion(
    tmp_path: Path,
) -> None:
    db_url = f"sqlite:///{tmp_path / 'repo.db'}"
    engine = create_db_engine(db_url)
    try:
        run_migrations(engine)
        repo = MeasurementRepository(create_session_factory(engine))

        loc = NormalizedLocation(
            id=8118,
            name="Karve Road, Pune",
            locality="Pune",
            timezone="Asia/Kolkata",
            country=NormalizedCountry(id=9, code="IN", name="India"),
            coordinates=NormalizedCoordinates(latitude=18.51, longitude=73.81),
            sensors=[
                NormalizedSensorSummary(
                    id=501,
                    name="pm25",
                    parameter_id=2,
                    parameter_name="pm25",
                    units="µg/m³",
                )
            ],
        )
        repo.upsert_location(loc)

        base = datetime(2026, 11, 1, 0, 0, tzinfo=UTC)
        batch1 = [_meas(base + timedelta(hours=i), 20.0 + i) for i in range(4)]
        batch1.append(_meas(base, 20.0))  # duplicate within same batch
        res1 = repo.save_measurements(
            sensor_id=501,
            data_granularity="hours",
            measurements=batch1,
            provenance=_provenance(),
        )
        assert res1.records_received == 5
        assert res1.records_inserted == 4
        assert res1.records_deduplicated == 1

        # Re-ingest overlapping range (hours 2, 3 already stored; hours 4, 5 new)
        batch2 = [_meas(base + timedelta(hours=i), 20.0 + i) for i in range(2, 6)]
        res2 = repo.save_measurements(
            sensor_id=501,
            data_granularity="hours",
            measurements=batch2,
            provenance=_provenance(minutes_offset=10),
        )
        assert res2.records_received == 4
        assert res2.records_inserted == 2
        assert res2.records_deduplicated == 2

        loaded = repo.load_measurements(sensor_id=501, data_granularity="hours")
        assert len(loaded) == 6
        assert [m.normalized_value for m in loaded] == [20.0, 21.0, 22.0, 23.0, 24.0, 25.0]

        latest_run = repo.get_latest_ingestion_run(501)
        assert latest_run is not None
        assert latest_run["records_inserted"] == 2
    finally:
        engine.dispose()


def test_normalize_database_url_maps_render_postgres_schemes() -> None:
    assert (
        normalize_database_url("postgres://user:pass@dpg-123.oregon-postgres.render.com/airscope")
        == "postgresql+psycopg://user:pass@dpg-123.oregon-postgres.render.com/airscope"
    )
    assert (
        normalize_database_url("postgresql://user:pass@host:5432/airscope")
        == "postgresql+psycopg://user:pass@host:5432/airscope"
    )
    assert (
        normalize_database_url("postgresql+psycopg://user:pass@host:5432/airscope")
        == "postgresql+psycopg://user:pass@host:5432/airscope"
    )
    assert normalize_database_url("sqlite:///./data/airscope.db") == "sqlite:///./data/airscope.db"
