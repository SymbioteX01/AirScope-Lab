"""Integration tests for FastAPI v1 routes using mocked OpenAQ SDK responses."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

from app.core.config import Settings
from app.ingestion.client import OpenAQAdapter
from app.main import create_app
from fastapi.testclient import TestClient

TEST_HEX_KEY = "c" * 64


def _fake_sdk_client() -> SimpleNamespace:
    headers = SimpleNamespace(
        x_ratelimit_limit=60,
        x_ratelimit_remaining=58,
        x_ratelimit_used=2,
        x_ratelimit_reset=50,
    )
    location_payload = {
        "id": 8118,
        "name": "Karve Road, Pune - MPCB",
        "locality": "Pune",
        "timezone": "Asia/Kolkata",
        "country": {"id": 9, "code": "IN", "name": "India"},
        "owner": {"id": 1, "name": "MPCB"},
        "provider": {"id": 2, "name": "CPCB"},
        "is_mobile": False,
        "is_monitor": True,
        "instruments": [{"id": 7, "name": "BAM-1020"}],
        "sensors": [
            {
                "id": 501,
                "name": "pm25 µg/m³",
                "parameter": {"id": 2, "name": "pm25", "units": "µg/m³", "display_name": "PM2.5"},
            }
        ],
        "coordinates": {"latitude": 18.5089, "longitude": 73.8165},
        "bounds": [73.8, 18.5, 73.9, 18.6],
        "distance": 4200.0,
        "datetime_first": {"utc": "2022-01-01T00:00:00Z", "local": "2022-01-01T05:30:00+05:30"},
        "datetime_last": {"utc": "2026-11-01T12:00:00Z", "local": "2026-11-01T17:30:00+05:30"},
        "licenses": [33],
    }
    license_payload = {
        "id": 33,
        "name": "CC BY 4.0",
        "commercial_use_allowed": True,
        "attribution_required": True,
        "share_alike_required": False,
        "modification_allowed": True,
        "redistribution_allowed": True,
        "source_url": "https://creativecommons.org/licenses/by/4.0/",
    }
    return SimpleNamespace(
        locations=SimpleNamespace(
            list=lambda **_kw: SimpleNamespace(
                results=[location_payload],
                meta=SimpleNamespace(found=1, page=1, limit=100),
                headers=headers,
            ),
            get=lambda locations_id: SimpleNamespace(
                results=[location_payload] if locations_id == 8118 else [],
                headers=headers,
            ),
            sensors=lambda locations_id: SimpleNamespace(
                results=location_payload["sensors"],
                headers=headers,
            ),
            latest=lambda locations_id: SimpleNamespace(
                results=[
                    {
                        "locations_id": locations_id,
                        "sensors_id": 501,
                        "datetime": {
                            "utc": "2026-11-01T12:00:00Z",
                            "local": "2026-11-01T17:30:00+05:30",
                        },
                        "value": 0.0,
                        "coordinates": {"latitude": 18.5089, "longitude": 73.8165},
                    },
                    {
                        "locations_id": locations_id,
                        "sensors_id": 502,
                        "datetime": {
                            "utc": "2026-11-01T12:00:00Z",
                            "local": "2026-11-01T17:30:00+05:30",
                        },
                        "value": None,
                        "coordinates": {"latitude": 18.5089, "longitude": 73.8165},
                    },
                ],
                headers=headers,
            ),
        ),
        sensors=SimpleNamespace(
            get=lambda sensors_id: SimpleNamespace(
                results=[
                    {
                        "id": sensors_id,
                        "name": "pm25 µg/m³",
                        "parameter": {"id": 2, "name": "pm25", "units": "µg/m³"},
                    }
                ],
                headers=headers,
            )
        ),
        measurements=SimpleNamespace(
            list=lambda **_kw: SimpleNamespace(
                results=[
                    {
                        "period": {
                            "label": "1hour",
                            "interval": "01:00:00",
                            "datetime_from": {
                                "utc": "2026-11-01T10:00:00Z",
                                "local": "2026-11-01T15:30:00+05:30",
                            },
                            "datetime_to": {
                                "utc": "2026-11-01T11:00:00Z",
                                "local": "2026-11-01T16:30:00+05:30",
                            },
                        },
                        "value": 0.055,
                        "parameter": {"id": 2, "name": "pm25", "units": "mg/m3"},
                        "coverage": None,
                        "summary": None,
                    }
                ],
                meta=SimpleNamespace(found=1),
                headers=headers,
            )
        ),
        licenses=SimpleNamespace(
            list=lambda **_kw: SimpleNamespace(
                results=[license_payload],
                meta=SimpleNamespace(found=1),
                headers=headers,
            ),
            get=lambda licenses_id: SimpleNamespace(
                results=[license_payload] if licenses_id == 33 else [],
                headers=headers,
            ),
        ),
        close=lambda: None,
    )


def _make_client(
    tmp_path: Path, *, api_key: str | None = TEST_HEX_KEY, rate_limit: int = 120
) -> TestClient:
    settings = Settings(
        airscope_env="test",
        openaq_api_key=api_key,
        cache_dir=tmp_path,
        cache_ttl_seconds=60,
        backend_rate_limit_per_minute=rate_limit,
        _env_file=None,
    )
    fake_sdk = _fake_sdk_client()
    app = create_app(
        settings,
        adapter_factory=lambda s: OpenAQAdapter(s, sdk_client_factory=lambda _cfg: fake_sdk),
    )
    return TestClient(app)


def test_health_endpoint_does_not_leak_secret_and_works_unconfigured(tmp_path: Path) -> None:
    with _make_client(tmp_path, api_key=None) as client:
        res = client.get("/api/v1/health")
        assert res.status_code == 200
        body = res.json()
        assert body["status"] == "ok"
        assert body["data"]["openaq_configured"] is False

        # Calling data endpoint without key yields safe 503 configuration_error
        loc_res = client.get("/api/v1/locations?preset=pune")
        assert loc_res.status_code == 503
        assert loc_res.json()["error_code"] == "configuration_error"


def test_locations_sensors_latest_measurements_and_licenses_endpoints(tmp_path: Path) -> None:
    with _make_client(tmp_path) as client:
        res = client.get("/api/v1/locations?preset=pune")
        assert res.status_code == 200
        assert TEST_HEX_KEY not in res.text
        payload = res.json()
        assert payload["data"][0]["id"] == 8118
        assert payload["provenance"]["licenses"][0]["attribution_required"] is True
        assert "not affiliated" in payload["provenance"]["non_affiliation_notice"].lower()

        latest = client.get("/api/v1/locations/8118/latest").json()["data"]
        assert latest[0]["is_zero"] is True and latest[0]["is_missing"] is False
        assert latest[1]["is_missing"] is True and latest[1]["value"] is None

        meas = client.get(
            "/api/v1/sensors/501/measurements",
            params={
                "data": "hours",
                "datetime_from": "2026-11-01T00:00:00Z",
                "datetime_to": "2026-11-01T12:00:00Z",
            },
        )
        assert meas.status_code == 200
        m_item = meas.json()["data"][0]
        assert m_item["raw_value"] == 0.055
        assert m_item["raw_unit"] == "mg/m3"
        assert m_item["normalized_value"] == 55.0
        assert m_item["normalized_unit"] == "µg/m³"

        lic = client.get("/api/v1/licenses")
        assert lic.status_code == 200
        assert lic.json()["data"][0]["id"] == 33


def test_input_validation_and_inbound_rate_limit_enforcement(tmp_path: Path) -> None:
    with _make_client(tmp_path, rate_limit=10) as client:
        bad_coords = client.get("/api/v1/locations?lat=18.5")
        assert bad_coords.status_code == 422
        assert bad_coords.json()["error_code"] == "validation_error"

        bad_bbox = client.get("/api/v1/locations?bbox=80,18,70,19")
        assert bad_bbox.status_code == 422

        # Burn remaining 8 requests (2 already used above) and verify 429 on the 11th
        for _ in range(8):
            r = client.get("/api/v1/licenses")
            assert r.status_code == 200
        limited = client.get("/api/v1/licenses")
        assert limited.status_code == 429
        assert limited.json()["error_code"] == "backend_rate_limit_exceeded"
