"""Integration tests for Phase 3 ingestion persistence, quality, anomalies, and analytics."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

from app.core.config import Settings
from app.ingestion.client import OpenAQAdapter
from app.main import create_app
from fastapi.testclient import TestClient

TEST_HEX_KEY = "d" * 64


def _mock_measurements_sdk() -> SimpleNamespace:
    base = datetime(2026, 11, 1, 0, 0, tzinfo=UTC)
    results = []
    for i in range(15):
        dt = base + timedelta(hours=i)
        val = 0.0 if i == 3 else (320.0 if i == 10 else 25.0 + (i % 4))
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
        x_ratelimit_remaining=57,
        x_ratelimit_used=3,
        x_ratelimit_reset=45,
    )
    return SimpleNamespace(
        measurements=SimpleNamespace(
            list=lambda **_kw: SimpleNamespace(
                results=results,
                meta=SimpleNamespace(found=len(results)),
                headers=headers,
            )
        ),
        close=lambda: None,
    )


def _client(tmp_path: Path) -> TestClient:
    settings = Settings(
        airscope_env="test",
        openaq_api_key=TEST_HEX_KEY,
        database_url=f"sqlite:///{tmp_path / 'phase3.db'}",
        cache_dir=tmp_path / "cache",
        cache_ttl_seconds=0,
        _env_file=None,
    )
    fake_sdk = _mock_measurements_sdk()
    app = create_app(
        settings,
        adapter_factory=lambda s: OpenAQAdapter(s, sdk_client_factory=lambda _cfg: fake_sdk),
    )
    return TestClient(app)


def test_ingest_quality_anomalies_analytics_and_summary_flow(tmp_path: Path) -> None:
    with _client(tmp_path) as client:
        health = client.get("/api/v1/health").json()["data"]
        assert health["database_migrations_applied"] == 3
        assert TEST_HEX_KEY not in str(health)

        ingest1 = client.post("/api/v1/sensors/501/ingest?data=hours")
        assert ingest1.status_code == 200
        d1 = ingest1.json()["data"]
        assert d1["records_received"] == 15
        assert d1["records_inserted"] == 15
        assert d1["records_deduplicated"] == 0

        # Re-ingesting identical measurements deduplicates cleanly
        ingest2 = client.post("/api/v1/sensors/501/ingest?data=hours")
        assert ingest2.status_code == 200
        d2 = ingest2.json()["data"]
        assert d2["records_inserted"] == 0
        assert d2["records_deduplicated"] == 15

        # Quality audit over stored measurements
        q_res = client.get("/api/v1/sensors/501/quality?source=stored")
        assert q_res.status_code == 200
        q_data = q_res.json()["data"]
        assert q_data["counts"]["valid_zero_count"] == 1
        assert q_data["counts"]["missing_value_percentage"] == 0.0
        assert q_data["overall_score"] > 0.0

        # Custom QualityConfig via POST
        q_custom = client.post(
            "/api/v1/sensors/501/quality?source=stored",
            json={"stale_after_hours": 8000.0},
        )
        assert q_custom.status_code == 200
        assert q_custom.json()["data"]["temporal_coverage"]["is_stale"] is False

        # Anomalies in IST display timezone
        a_res = client.get(
            "/api/v1/sensors/501/anomalies",
            params={
                "source": "stored",
                "methods": "iqr,modified_zscore",
                "display_timezone": "Asia/Kolkata",
            },
        )
        assert a_res.status_code == 200
        a_data = a_res.json()["data"]
        assert len(a_data["anomalies"]) >= 2
        flagged_values = {rec["normalized_value"] for rec in a_data["anomalies"]}
        assert 320.0 in flagged_values
        assert 0.0 in flagged_values
        assert all(rec["timestamp_display"].endswith("+05:30") for rec in a_data["anomalies"])

        # Invalid anomaly method -> 422
        bad_method = client.get("/api/v1/sensors/501/anomalies?methods=isolation_forest")
        assert bad_method.status_code == 422

        # Historical analytics in IST
        h_res = client.get(
            "/api/v1/sensors/501/analytics",
            params={"source": "stored", "granularity": "daily", "display_timezone": "Asia/Kolkata"},
        )
        assert h_res.status_code == 200
        h_data = h_res.json()["data"]
        assert h_data["distribution"]["count"] == 15
        assert h_data["distribution"]["valid_zero_count"] == 1
        assert len(h_data["series"]) >= 1

        # Unified frontend-ready workbench summary
        sum_res = client.get("/api/v1/sensors/501/summary?source=stored")
        assert sum_res.status_code == 200
        sum_data = sum_res.json()["data"]
        assert sum_data["data_source_used"] == "stored"
        assert sum_data["records_evaluated"] == 15
        assert sum_data["latest_ingestion_run"]["records_deduplicated"] == 15
        assert len(sum_data["time_series_preview"]) == 15
