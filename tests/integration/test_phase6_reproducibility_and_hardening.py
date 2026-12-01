"""Phase 6 tests verifying immutable run measurement snapshots and backend hardening."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

from app.core.config import Settings
from app.core.database import MeasurementModel, create_db_engine
from app.ingestion.client import OpenAQAdapter
from app.main import create_app
from fastapi.testclient import TestClient
from sqlalchemy import delete

TEST_HEX_KEY = "f" * 64


def _make_batch(start_hour: int, count: int) -> list[dict]:
    base = datetime(2026, 11, 1, 0, 0, tzinfo=UTC)
    items = []
    for i in range(start_hour, start_hour + count):
        dt = base + timedelta(hours=i)
        items.append(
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
                "value": 0.0 if i == 1 else 20.0 + i,
                "parameter": {"id": 2, "name": "pm25", "units": "µg/m³", "display_name": "PM2.5"},
                "coverage": None,
                "summary": None,
            }
        )
    return items


def test_run_measurement_export_is_immutable_across_later_ingestions_and_deletions(
    tmp_path: Path,
) -> None:
    db_path = tmp_path / "repro.db"
    state = {"batch": _make_batch(0, 10)}

    fake_sdk = SimpleNamespace(
        measurements=SimpleNamespace(
            list=lambda **_kw: SimpleNamespace(
                results=state["batch"],
                meta=SimpleNamespace(found=len(state["batch"])),
                headers=None,
            )
        ),
        close=lambda: None,
    )
    settings = Settings(
        airscope_env="test",
        openaq_api_key=TEST_HEX_KEY,
        database_url=f"sqlite:///{db_path}",
        cache_dir=tmp_path / "cache",
        cache_ttl_seconds=0,
        _env_file=None,
    )
    app = create_app(
        settings,
        adapter_factory=lambda s: OpenAQAdapter(s, sdk_client_factory=lambda _cfg: fake_sdk),
    )

    with TestClient(app) as client:
        # 1. Execute Run A with 10 initial hourly measurements (hours 0..9)
        run_a = client.post(
            "/api/v1/runs/execute",
            json={
                "location_id": 8118,
                "sensor_id": 501,
                "data_granularity": "hours",
                "source_mode": "live",
            },
        ).json()["data"]
        assert run_a["records_evaluated"] == 10

        # 2. Later ingest 5 NEW measurements (hours 10..14) into the same sensor & open window
        state["batch"] = _make_batch(10, 5)
        ing = client.post("/api/v1/sensors/501/ingest?data=hours").json()["data"]
        assert ing["records_inserted"] == 5

        # 3. Export Run A measurements -> MUST still export exact 10 pinned rows, NOT 15!
        csv_a = client.get(f"/api/v1/runs/{run_a['id']}/export/csv?dataset=measurements")
        assert csv_a.status_code == 200
        assert csv_a.headers["x-airscope-snapshot-integrity"] == "complete"
        assert "snapshot_integrity=complete (pinned_records=10)" in csv_a.text
        data_rows_a = [
            line
            for line in csv_a.text.splitlines()
            if line and not line.startswith("#") and not line.startswith("datetime_from_utc")
        ]
        assert len(data_rows_a) == 10

        # 4. Run B using stored mode now sees all 15 rows
        run_b = client.post(
            "/api/v1/runs/execute",
            json={
                "location_id": 8118,
                "sensor_id": 501,
                "data_granularity": "hours",
                "source_mode": "stored",
            },
        ).json()["data"]
        assert run_b["records_evaluated"] == 15

        # 5. Stored-mode invalid window validation returns 422
        bad_win = client.get(
            "/api/v1/sensors/501/quality",
            params={
                "source": "stored",
                "data": "hours",
                "datetime_from": "2026-11-02T00:00:00Z",
                "datetime_to": "2026-11-01T00:00:00Z",
            },
        )
        assert bad_win.status_code == 422

    # 6. Simulate partial and complete deletion of Run A's pinned rows in DB
    engine = create_db_engine(f"sqlite:///{db_path}")
    try:
        with engine.begin() as conn:
            conn.execute(
                delete(MeasurementModel).where(
                    MeasurementModel.sensor_id == 501,
                    MeasurementModel.datetime_from_utc == datetime(2026, 11, 1, 0, 0, tzinfo=UTC),
                )
            )
    finally:
        engine.dispose()

    with TestClient(app) as client:
        partial_csv = client.get(f"/api/v1/runs/{run_a['id']}/export/csv?dataset=measurements")
        assert partial_csv.status_code == 200
        assert partial_csv.headers["x-airscope-snapshot-integrity"] == "partial_missing"
        assert "missing_deleted=1" in partial_csv.text

    engine = create_db_engine(f"sqlite:///{db_path}")
    try:
        with engine.begin() as conn:
            conn.execute(
                delete(MeasurementModel).where(
                    MeasurementModel.sensor_id == 501,
                    MeasurementModel.datetime_from_utc < datetime(2026, 11, 1, 10, 0, tzinfo=UTC),
                )
            )
    finally:
        engine.dispose()

    with TestClient(app) as client:
        gone_csv = client.get(f"/api/v1/runs/{run_a['id']}/export/csv?dataset=measurements")
        assert gone_csv.status_code == 404
        assert gone_csv.json()["error_code"] == "not_found"
