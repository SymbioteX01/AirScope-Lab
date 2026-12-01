"""Idempotent versioned schema migration runner for SQLite and PostgreSQL."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import inspect, select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from app.core.database import Base, SchemaMigrationModel


@dataclass(frozen=True, slots=True)
class MigrationSpec:
    """Versioned schema migration definition."""

    version: str
    name: str


MIGRATIONS: tuple[MigrationSpec, ...] = (
    MigrationSpec(
        version="0001",
        name="initial_locations_sensors_ingestion_runs_measurements",
    ),
    MigrationSpec(
        version="0002",
        name="add_research_workspaces_and_runs",
    ),
    MigrationSpec(
        version="0003",
        name="add_research_run_measurement_manifest",
    ),
)


def run_migrations(engine: Engine) -> list[str]:
    """Apply pending schema migrations idempotently and return newly applied versions."""
    inspector = inspect(engine)
    existing_tables = set(inspector.get_table_names())

    # Create all declared tables if missing (idempotent across SQLite and PostgreSQL)
    Base.metadata.create_all(bind=engine)

    newly_applied: list[str] = []
    with Session(engine) as session:
        applied_versions: set[str] = set()
        if "schema_migrations" in existing_tables or inspect(engine).has_table("schema_migrations"):
            rows = session.scalars(select(SchemaMigrationModel.version)).all()
            applied_versions = set(rows)

        for spec in MIGRATIONS:
            if spec.version not in applied_versions:
                session.add(
                    SchemaMigrationModel(
                        version=spec.version,
                        name=spec.name,
                        applied_at_utc=datetime.now(UTC),
                    )
                )
                newly_applied.append(spec.version)
        session.commit()

    return newly_applied


def get_applied_migrations(engine: Engine) -> list[dict[str, str]]:
    """Return applied migration records ordered by version."""
    if not inspect(engine).has_table("schema_migrations"):
        return []
    with Session(engine) as session:
        rows = session.scalars(
            select(SchemaMigrationModel).order_by(SchemaMigrationModel.version)
        ).all()
        return [
            {
                "version": row.version,
                "name": row.name,
                "applied_at_utc": row.applied_at_utc.isoformat(),
            }
            for row in rows
        ]
