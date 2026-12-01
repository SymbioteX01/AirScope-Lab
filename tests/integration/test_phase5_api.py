"""Integration tests for Phase 5 workspaces, runs, comparisons, CSV/PDF exports, and AI context."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

from app.core.config import Settings
from app.ingestion.client import OpenAQAdapter
from app.main import create_app
from fastapi.testclient import TestClient
from openaq.core.exceptions import NotFoundError

TEST_HEX_KEY = "e" * 64


def _mock_sdk_with_missing_sensor_support() -> SimpleNamespace:
    base = datetime(2026, 11, 1, 0, 0, tzinfo=UTC)
    results = []
    for i in range(15):
        dt = base + timedelta(hours=i)
        val = 0.0 if i == 2 else (280.0 if i == 11 else 30.0 + (i % 5))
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
                "value": val,
                "parameter": {"id": 2, "name": "pm25", "units": "µg/m³", "display_name": "PM2.5"},
                "coverage": None,
                "summary": None,
            }
        )

    headers = SimpleNamespace(
        x_ratelimit_limit=60,
        x_ratelimit_remaining=56,
        x_ratelimit_used=4,
        x_ratelimit_reset=40,
    )

    def _list_measurements(**kwargs):
        if kwargs.get("sensors_id") == 999999:
            raise NotFoundError("Sensor not found")
        return SimpleNamespace(
            results=results,
            meta=SimpleNamespace(found=len(results)),
            headers=headers,
        )

    return SimpleNamespace(
        measurements=SimpleNamespace(list=_list_measurements),
        close=lambda: None,
    )


def _client(tmp_path: Path) -> TestClient:
    settings = Settings(
        airscope_env="test",
        openaq_api_key=TEST_HEX_KEY,
        database_url=f"sqlite:///{tmp_path / 'phase5.db'}",
        cache_dir=tmp_path / "cache",
        cache_ttl_seconds=0,
        _env_file=None,
    )
    fake_sdk = _mock_sdk_with_missing_sensor_support()
    app = create_app(
        settings,
        adapter_factory=lambda s: OpenAQAdapter(s, sdk_client_factory=lambda _cfg: fake_sdk),
    )
    return TestClient(app)


def test_workspace_crud_run_execution_comparison_exports_and_ai_context(tmp_path: Path) -> None:
    with _client(tmp_path) as client:
        # Health confirms 2 migrations applied and AI disabled by default
        health = client.get("/api/v1/health").json()["data"]
        assert health["database_migrations_applied"] == 3
        assert health["ai_enabled"] is False

        # 1. Create workspace
        ws_res = client.post(
            "/api/v1/workspaces",
            json={
                "name": "Pune Shivajinagar PM2.5",
                "description": "Reproducible baseline",
                "location_id": 8118,
                "location_name": "Shivajinagar, Pune",
                "sensor_id": 501,
                "parameter_name": "pm25",
                "units": "µg/m³",
                "data_granularity": "hours",
                "display_timezone": "Asia/Kolkata",
                "source_mode": "auto",
            },
        )
        assert ws_res.status_code == 201
        ws_id = ws_res.json()["data"]["id"]

        # 2. List & Patch workspace
        assert len(client.get("/api/v1/workspaces").json()["data"]) == 1
        patch_res = client.patch(
            f"/api/v1/workspaces/{ws_id}",
            json={"notes": "Updated notes for run A"},
        )
        assert patch_res.status_code == 200
        assert patch_res.json()["data"]["notes"] == "Updated notes for run A"

        # 3. Execute Run A from workspace (live fetch + persistence)
        run_a_res = client.post(f"/api/v1/workspaces/{ws_id}/run")
        assert run_a_res.status_code == 200
        run_a = run_a_res.json()["data"]
        assert run_a["status"] == "success"
        assert run_a["data_source_used"] == "live"
        assert run_a["records_evaluated"] == 15
        assert run_a["quality_result"]["counts"]["valid_zero_count"] == 1

        # 4. Execute Run B with UTC timezone & stored source
        run_b_res = client.post(
            "/api/v1/runs/execute",
            json={
                "workspace_id": ws_id,
                "location_id": 8118,
                "location_name": "Shivajinagar, Pune",
                "sensor_id": 501,
                "data_granularity": "hours",
                "display_timezone": "UTC",
                "source_mode": "stored",
            },
        )
        assert run_b_res.status_code == 200
        run_b = run_b_res.json()["data"]
        assert run_b["data_source_used"] == "stored"

        # 5. Compare Run A and Run B
        cmp_res = client.get(f"/api/v1/runs/compare?run_a={run_a['id']}&run_b={run_b['id']}")
        assert cmp_res.status_code == 200
        cfg_diffs = {d["field"] for d in cmp_res.json()["data"]["configuration_differences"]}
        assert "display_timezone" in cfg_diffs
        assert "source_mode" in cfg_diffs

        # 6. Export all 5 CSV types + PDF report + AI-ready context
        for dataset in ("measurements", "quality", "anomalies", "analytics", "run_metadata"):
            csv_res = client.get(f"/api/v1/runs/{run_a['id']}/export/csv?dataset={dataset}")
            assert csv_res.status_code == 200
            assert "text/csv" in csv_res.headers["content-type"]
            assert "AirScope Lab CSV Export" in csv_res.text

        pdf_res = client.get(f"/api/v1/runs/{run_a['id']}/export/pdf")
        assert pdf_res.status_code == 200
        assert pdf_res.headers["content-type"] == "application/pdf"
        assert pdf_res.content.startswith(b"%PDF-")

        ai_res = client.get(f"/api/v1/runs/{run_a['id']}/ai-context")
        assert ai_res.status_code == 200
        ai_data = ai_res.json()["data"]
        assert ai_data["status"] == "disabled"
        assert ai_data["research_context"]["analysis_summary"]["data_sufficiency"] == "sufficient"
        assert TEST_HEX_KEY not in ai_res.text

        # Ad-hoc sensor CSV export
        adhoc_csv = client.get("/api/v1/sensors/501/export/csv?dataset=measurements&source=stored")
        assert adhoc_csv.status_code == 200
        assert "pm25" in adhoc_csv.text

        # 7. Unavailable sensor during run execution records failed run gracefully
        failed_res = client.post(
            "/api/v1/runs/execute",
            json={
                "location_id": 8118,
                "sensor_id": 999999,
                "data_granularity": "hours",
                "source_mode": "live",
            },
        )
        assert failed_res.status_code == 200
        failed_run = failed_res.json()["data"]
        assert failed_run["status"] == "failed"
        assert "not found" in failed_run["error_message"].lower()

        # Exporting quality CSV on a failed run returns clean 422 error
        bad_csv = client.get(f"/api/v1/runs/{failed_run['id']}/export/csv?dataset=quality")
        assert bad_csv.status_code == 422

        # Exporting PDF on a failed run still produces valid PDF report
        failed_pdf = client.get(f"/api/v1/runs/{failed_run['id']}/export/pdf")
        assert failed_pdf.status_code == 200
        assert failed_pdf.content.startswith(b"%PDF-")

        # 8. Delete workspace; immutable runs remain accessible
        del_res = client.delete(f"/api/v1/workspaces/{ws_id}")
        assert del_res.status_code == 200
        run_after_del = client.get(f"/api/v1/runs/{run_a['id']}")
        assert run_after_del.status_code == 200
        assert run_after_del.json()["data"]["workspace_id"] is None
        assert run_after_del.json()["data"]["workspace_name_snapshot"] == "Pune Shivajinagar PM2.5"
