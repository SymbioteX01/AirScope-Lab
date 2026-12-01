"""PostgreSQL compatibility tests (executed when AIRSCOPE_TEST_POSTGRES_URL is provided)."""

from __future__ import annotations

import os
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import pytest
from app.core.config import Settings
from app.core.database import MeasurementModel, create_db_engine, create_session_factory
from app.core.migrations import get_applied_migrations, run_migrations
from app.ingestion.client import OpenAQAdapter
from app.main import create_app
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

PG_URL = os.environ.get("AIRSCOPE_TEST_POSTGRES_URL", "").strip()

pytestmark = pytest.mark.skipif(
    not PG_URL,
    reason="AIRSCOPE_TEST_POSTGRES_URL not set; PostgreSQL integration checks skipped cleanly.",
)


def _mock_pg_sdk() -> SimpleNamespace:
    base = datetime(2026, 11, 1, 0, 0, tzinfo=UTC)
    results = []
    for i in range(6):
        dt = base + timedelta(hours=i)
        results.append(
            {
                "period": {
                    "label": "1hour",
                    "interval": "01:00:00",
                    "datetime_from": {"utc": dt.isoformat(), "local": dt.isoformat()},
                    "datetime_to": {
                        "utc": (dt + timedelta(hours=1)).isoformat(),
                        "local": (dt + timedelta(hours=1)).isoformat(),
                    },
                },
                "value": 0.0 if i == 1 else 25.0 + i,
                "parameter": {"id": 2, "name": "pm25", "units": "µg/m³", "display_name": "PM2.5"},
                "coverage": None,
                "summary": None,
            }
        )
    return SimpleNamespace(
        measurements=SimpleNamespace(
            list=lambda **_kw: SimpleNamespace(
                results=results,
                meta=SimpleNamespace(found=len(results)),
                headers=None,
            )
        ),
        close=lambda: None,
    )


def test_postgresql_migrations_persistence_constraints_and_rollback(tmp_path: Path) -> None:
    engine = create_db_engine(PG_URL)
    applied_first = run_migrations(engine)
    assert applied_first == ["0001", "0002", "0003"] or get_applied_migrations(engine) == [
        "0001",
        "0002",
        "0003",
    ]
    # Idempotency check
    assert run_migrations(engine) == []

    # Verify rollback behavior does not persist uncommitted rows
    session_factory = create_session_factory(engine)
    with session_factory() as session:
        before_count = session.scalar(select(func.count(MeasurementModel.id))) or 0
        # Violating FK constraint must rollback cleanly
        with pytest.raises(IntegrityError):
            session.add(
                MeasurementModel(
                    sensor_id=9999999,
                    ingestion_run_id="nonexistent-run",
                    data_granularity="hours",
                    parameter_name="pm25",
                    raw_value=12.0,
                    raw_unit="µg/m³",
                    normalized_value=12.0,
                    normalized_unit="µg/m³",
                    is_missing=False,
                    is_zero=False,
                    record_fingerprint="fp-rollback",
                )
            )
            session.commit()
        session.rollback()
        after_count = session.scalar(select(func.count(MeasurementModel.id))) or 0
        assert after_count == before_count
    engine.dispose()

    # Exercise full FastAPI app + dedup + workspace CRUD + run manifest on PostgreSQL
    settings = Settings(
        airscope_env="test",
        openaq_api_key="a" * 64,
        database_url=PG_URL,
        cache_dir=tmp_path / "pg-cache",
        cache_ttl_seconds=0,
        _env_file=None,
    )
    fake_sdk = _mock_pg_sdk()
    app = create_app(
        settings,
        adapter_factory=lambda s: OpenAQAdapter(s, sdk_client_factory=lambda _cfg: fake_sdk),
    )
    with TestClient(app) as client:
        health = client.get("/api/v1/health").json()["data"]
        assert health["database_backend"] == "postgresql"
        assert health["database_migrations_applied"] == 3

        ing1 = client.post("/api/v1/sensors/501/ingest?data=hours").json()["data"]
        assert ing1["records_inserted"] == 6

        # Second ingest must deduplicate identically on PostgreSQL unique constraint
        ing2 = client.post("/api/v1/sensors/501/ingest?data=hours").json()["data"]
        assert ing2["records_inserted"] == 0
        assert ing2["records_deduplicated"] == 6

        ws = client.post(
            "/api/v1/workspaces",
            json={
                "name": "Postgres Repro Workspace",
                "location_id": 8118,
                "sensor_id": 501,
                "parameter_name": "pm25",
                "units": "µg/m³",
                "data_granularity": "hours",
                "display_timezone": "Asia/Kolkata",
                "source_mode": "stored",
            },
        ).json()["data"]

        run = client.post(f"/api/v1/workspaces/{ws['id']}/run").json()["data"]
        assert run["status"] == "success"
        assert run["records_evaluated"] == 6

        csv_res = client.get(f"/api/v1/runs/{run['id']}/export/csv?dataset=measurements")
        assert csv_res.status_code == 200
        assert csv_res.headers["x-airscope-snapshot-integrity"] == "complete"
        assert ",0.0," in csv_res.text

        del_res = client.delete(f"/api/v1/workspaces/{ws['id']}")
        assert del_res.status_code == 200
