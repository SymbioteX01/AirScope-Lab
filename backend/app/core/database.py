"""SQLAlchemy database engine, ORM models, and session management (SQLite & PostgreSQL)."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    create_engine,
    event,
)
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, sessionmaker


def utc_now() -> datetime:
    """Return timezone-aware UTC timestamp."""
    return datetime.now(UTC)


class Base(DeclarativeBase):
    """Declarative base for AirScope Lab ORM models."""


class SchemaMigrationModel(Base):
    """Tracks applied database schema migration versions."""

    __tablename__ = "schema_migrations"

    version: Mapped[str] = mapped_column(String(32), primary_key=True)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    applied_at_utc: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now
    )


class LocationModel(Base):
    """Persisted OpenAQ monitoring location metadata."""

    __tablename__ = "locations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    locality: Mapped[str | None] = mapped_column(String(255), nullable=True)
    timezone: Mapped[str | None] = mapped_column(String(64), nullable=True)
    country_code: Mapped[str | None] = mapped_column(String(8), nullable=True, index=True)
    country_name: Mapped[str | None] = mapped_column(String(128), nullable=True)
    owner_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    provider_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    is_mobile: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    is_monitor: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    latitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    longitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    license_ids_json: Mapped[list[int]] = mapped_column(JSON, nullable=False, default=list)
    datetime_first_utc: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    datetime_last_utc: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    updated_at_utc: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now
    )


class SensorModel(Base):
    """Persisted OpenAQ sensor channel metadata."""

    __tablename__ = "sensors"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    location_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("locations.id", ondelete="SET NULL"), nullable=True, index=True
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    parameter_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    parameter_name: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    parameter_display_name: Mapped[str | None] = mapped_column(String(128), nullable=True)
    units: Mapped[str] = mapped_column(String(64), nullable=False)
    datetime_first_utc: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    datetime_last_utc: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    updated_at_utc: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now
    )


class IngestionRunModel(Base):
    """Provenance and audit record for each ingestion batch."""

    __tablename__ = "ingestion_runs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    sensor_id: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    data_granularity: Mapped[str] = mapped_column(String(32), nullable=False)
    endpoint: Mapped[str] = mapped_column(String(255), nullable=False)
    query_params_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    retrieved_at_utc: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, index=True
    )
    sdk_version: Mapped[str] = mapped_column(String(32), nullable=False)
    cache_hit: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    records_received: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    records_inserted: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    records_deduplicated: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    licenses_json: Mapped[list[dict[str, Any]]] = mapped_column(JSON, nullable=False, default=list)
    non_affiliation_notice: Mapped[str] = mapped_column(Text, nullable=False)


class MeasurementModel(Base):
    """Persisted normalized measurement with deduplication fingerprint and raw preservation."""

    __tablename__ = "measurements"
    __table_args__ = (
        UniqueConstraint("sensor_id", "record_fingerprint", name="uq_measurements_sensor_fp"),
        Index("ix_measurements_sensor_dt_from", "sensor_id", "datetime_from_utc"),
        Index("ix_measurements_sensor_granularity", "sensor_id", "data_granularity"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    sensor_id: Mapped[int] = mapped_column(Integer, nullable=False)
    ingestion_run_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("ingestion_runs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    data_granularity: Mapped[str] = mapped_column(String(32), nullable=False, default="hours")
    period_label: Mapped[str | None] = mapped_column(String(64), nullable=True)
    interval_str: Mapped[str | None] = mapped_column(String(64), nullable=True)
    datetime_from_utc: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    datetime_to_utc: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    datetime_from_local: Mapped[str | None] = mapped_column(String(64), nullable=True)
    datetime_to_local: Mapped[str | None] = mapped_column(String(64), nullable=True)
    parameter_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    parameter_name: Mapped[str] = mapped_column(String(64), nullable=False)
    parameter_display_name: Mapped[str | None] = mapped_column(String(128), nullable=True)
    raw_value: Mapped[float | None] = mapped_column(Float, nullable=True)
    raw_unit: Mapped[str] = mapped_column(String(64), nullable=False)
    normalized_value: Mapped[float | None] = mapped_column(Float, nullable=True)
    normalized_unit: Mapped[str] = mapped_column(String(64), nullable=False)
    unit_conversion_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_missing: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_zero: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    quality_flags_json: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    record_fingerprint: Mapped[str] = mapped_column(String(64), nullable=False)


class ResearchWorkspaceModel(Base):
    """Saved reproducible analysis configuration (contains zero credentials)."""

    __tablename__ = "research_workspaces"
    __table_args__ = (Index("ix_research_workspaces_sensor", "sensor_id"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    location_id: Mapped[int] = mapped_column(Integer, nullable=False)
    location_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    sensor_id: Mapped[int] = mapped_column(Integer, nullable=False)
    parameter_name: Mapped[str | None] = mapped_column(String(64), nullable=True)
    parameter_display_name: Mapped[str | None] = mapped_column(String(128), nullable=True)
    units: Mapped[str | None] = mapped_column(String(64), nullable=True)
    data_granularity: Mapped[str] = mapped_column(String(32), nullable=False, default="hours")
    datetime_from_utc: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    datetime_to_utc: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    date_from: Mapped[str | None] = mapped_column(String(16), nullable=True)
    date_to: Mapped[str | None] = mapped_column(String(16), nullable=True)
    display_timezone: Mapped[str] = mapped_column(
        String(32), nullable=False, default="Asia/Kolkata"
    )
    source_mode: Mapped[str] = mapped_column(String(16), nullable=False, default="auto")
    quality_config_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    anomaly_config_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    analytics_config_json: Mapped[dict[str, Any]] = mapped_column(
        JSON, nullable=False, default=dict
    )
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at_utc: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now
    )
    updated_at_utc: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now
    )


class ResearchRunModel(Base):
    """Immutable snapshot of a completed, partial, or failed research execution."""

    __tablename__ = "research_runs"
    __table_args__ = (
        Index("ix_research_runs_workspace_exec", "workspace_id", "executed_at_utc"),
        Index("ix_research_runs_sensor_exec", "sensor_id", "executed_at_utc"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    workspace_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("research_workspaces.id", ondelete="SET NULL"),
        nullable=True,
    )
    workspace_name_snapshot: Mapped[str | None] = mapped_column(String(160), nullable=True)
    location_id: Mapped[int] = mapped_column(Integer, nullable=False)
    location_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    sensor_id: Mapped[int] = mapped_column(Integer, nullable=False)
    parameter_name: Mapped[str | None] = mapped_column(String(64), nullable=True)
    units: Mapped[str | None] = mapped_column(String(64), nullable=True)
    data_granularity: Mapped[str] = mapped_column(String(32), nullable=False)
    datetime_from_utc: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    datetime_to_utc: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    date_from: Mapped[str | None] = mapped_column(String(16), nullable=True)
    date_to: Mapped[str | None] = mapped_column(String(16), nullable=True)
    display_timezone: Mapped[str] = mapped_column(String(32), nullable=False)
    source_mode: Mapped[str] = mapped_column(String(16), nullable=False)
    data_source_used: Mapped[str | None] = mapped_column(String(16), nullable=True)
    ingestion_run_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("ingestion_runs.id", ondelete="SET NULL"),
        nullable=True,
    )
    records_evaluated: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    quality_config_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    quality_result_json: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    anomaly_config_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    anomaly_result_json: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    analytics_config_json: Mapped[dict[str, Any]] = mapped_column(
        JSON, nullable=False, default=dict
    )
    analytics_result_json: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    provenance_json: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    licenses_json: Mapped[list[dict[str, Any]]] = mapped_column(JSON, nullable=False, default=list)
    executed_at_utc: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now
    )


class ResearchRunMeasurementModel(Base):
    """Immutable ordered manifest pinning a ResearchRun to exact persisted measurements."""

    __tablename__ = "research_run_measurements"
    __table_args__ = (
        UniqueConstraint("research_run_id", "seq_idx", name="uq_run_meas_seq"),
        Index("ix_run_meas_run_id", "research_run_id"),
        Index("ix_run_meas_measurement_id", "measurement_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    research_run_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("research_runs.id", ondelete="CASCADE"),
        nullable=False,
    )
    measurement_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey("measurements.id", ondelete="SET NULL"),
        nullable=True,
    )
    record_fingerprint: Mapped[str] = mapped_column(String(64), nullable=False)
    seq_idx: Mapped[int] = mapped_column(Integer, nullable=False)


def normalize_database_url(database_url: str) -> str:
    """Normalize provider PostgreSQL URLs to SQLAlchemy's psycopg v3 dialect."""
    cleaned = database_url.strip()
    if cleaned.startswith("postgres://"):
        return "postgresql+psycopg://" + cleaned.removeprefix("postgres://")
    if cleaned.startswith("postgresql://"):
        return "postgresql+psycopg://" + cleaned.removeprefix("postgresql://")
    return cleaned


def create_db_engine(database_url: str) -> Engine:
    """Create a SQLAlchemy engine for SQLite or PostgreSQL, ensuring SQLite paths exist."""
    normalized_url = normalize_database_url(database_url)
    connect_args: dict[str, Any] = {}
    if normalized_url.startswith("sqlite"):
        connect_args["check_same_thread"] = False
        raw_path = normalized_url.removeprefix("sqlite:///")
        if raw_path and raw_path != ":memory:":
            db_file = Path(raw_path)
            db_file.parent.mkdir(parents=True, exist_ok=True)

    engine = create_engine(
        normalized_url,
        connect_args=connect_args,
        pool_pre_ping=not normalized_url.startswith("sqlite"),
        future=True,
    )

    if normalized_url.startswith("sqlite"):

        @event.listens_for(engine, "connect")
        def _set_sqlite_pragma(dbapi_connection: Any, _connection_record: Any) -> None:
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()

    return engine


def create_session_factory(engine: Engine) -> sessionmaker[Session]:
    """Return a configured SQLAlchemy sessionmaker."""
    return sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
