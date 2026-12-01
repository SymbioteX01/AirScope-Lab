"""Local E2E test backend server using mocked OpenAQ SDK and isolated temporary SQLite."""

from __future__ import annotations

import argparse
import shutil
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import uvicorn

BACKEND_DIR = Path(__file__).resolve().parents[2] / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import Settings  # noqa: E402
from app.ingestion.client import OpenAQAdapter  # noqa: E402
from app.main import create_app  # noqa: E402

TEST_HEX_KEY = "e" * 64


def _build_mock_sdk() -> SimpleNamespace:
    headers = SimpleNamespace(
        x_ratelimit_limit=60,
        x_ratelimit_remaining=55,
        x_ratelimit_used=5,
        x_ratelimit_reset=45,
    )
    location_pune_karve = {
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
                "name": "pm25 ug/m3",
                "parameter": {"id": 2, "name": "pm25", "units": "µg/m³", "display_name": "PM2.5"},
            },
            {
                "id": 502,
                "name": "no2 ug/m3",
                "parameter": {"id": 5, "name": "no2", "units": "µg/m³", "display_name": "NO2"},
            },
        ],
        "coordinates": {"latitude": 18.5089, "longitude": 73.8165},
        "bounds": [73.8, 18.5, 73.9, 18.6],
        "distance": 4200.0,
        "datetime_first": {"utc": "2022-01-01T00:00:00Z", "local": "2022-01-01T05:30:00+05:30"},
        "datetime_last": {"utc": "2026-11-01T12:00:00Z", "local": "2026-11-01T17:30:00+05:30"},
        "licenses": [33],
    }
    location_pune_bhosari = {
        "id": 8119,
        "name": "Bhosari, Pune - MPCB",
        "locality": "Pune",
        "timezone": "Asia/Kolkata",
        "country": {"id": 9, "code": "IN", "name": "India"},
        "owner": {"id": 1, "name": "MPCB"},
        "provider": {"id": 2, "name": "CPCB"},
        "is_mobile": False,
        "is_monitor": True,
        "instruments": [{"id": 8, "name": "Grimm-180"}],
        "sensors": [
            {
                "id": 601,
                "name": "pm25 ug/m3",
                "parameter": {"id": 2, "name": "pm25", "units": "µg/m³", "display_name": "PM2.5"},
            }
        ],
        "coordinates": {"latitude": 18.6298, "longitude": 73.8475},
        "bounds": [73.8, 18.6, 73.9, 18.7],
        "distance": 12400.0,
        "datetime_first": {"utc": "2023-01-01T00:00:00Z", "local": "2023-01-01T05:30:00+05:30"},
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

    base = datetime(2026, 11, 1, 0, 0, tzinfo=UTC)
    measurements_501 = []
    for i in range(18):
        dt = base + timedelta(hours=i)
        if i == 2:
            val = 0.0  # Valid zero reading preserved
        elif i == 11:
            val = 285.0  # Statistical spike
        elif i == 14:
            val = None  # Explicit missing reading
        else:
            val = 28.0 + float(i % 6)
        measurements_501.append(
            {
                "period": {
                    "label": "1hour",
                    "interval": "01:00:00",
                    "datetime_from": {
                        "utc": dt.isoformat(),
                        "local": dt.astimezone().isoformat(),
                    },
                    "datetime_to": {
                        "utc": (dt + timedelta(hours=1)).isoformat(),
                        "local": (dt + timedelta(hours=1)).astimezone().isoformat(),
                    },
                },
                "value": val,
                "parameter": {
                    "id": 2,
                    "name": "pm25",
                    "units": "µg/m³",
                    "display_name": "PM2.5",
                },
                "coverage": None,
                "summary": None,
            }
        )

    locations_map = {8118: location_pune_karve, 8119: location_pune_bhosari}

    return SimpleNamespace(
        locations=SimpleNamespace(
            list=lambda **_kw: SimpleNamespace(
                results=[location_pune_karve, location_pune_bhosari],
                meta=SimpleNamespace(found=2, page=1, limit=100),
                headers=headers,
            ),
            get=lambda locations_id: SimpleNamespace(
                results=[locations_map[locations_id]] if locations_id in locations_map else [],
                headers=headers,
            ),
            sensors=lambda locations_id: SimpleNamespace(
                results=locations_map.get(locations_id, {}).get("sensors", []),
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
                        "name": "pm25 ug/m3" if sensors_id != 502 else "no2 ug/m3",
                        "parameter": (
                            {"id": 2, "name": "pm25", "units": "µg/m³"}
                            if sensors_id != 502
                            else {"id": 5, "name": "no2", "units": "µg/m³"}
                        ),
                    }
                ],
                headers=headers,
            )
        ),
        measurements=SimpleNamespace(
            list=lambda **_kw: SimpleNamespace(
                results=measurements_501,
                meta=SimpleNamespace(found=len(measurements_501)),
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


def main() -> None:
    parser = argparse.ArgumentParser(description="Run E2E backend server with mocked OpenAQ SDK")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--state-dir", required=True)
    args = parser.parse_args()

    state_dir = Path(args.state_dir)
    shutil.rmtree(state_dir, ignore_errors=True)
    state_dir.mkdir(parents=True, exist_ok=True)
    settings = Settings(
        airscope_env="test",
        openaq_api_key=TEST_HEX_KEY,
        database_url=f"sqlite:///{state_dir / 'e2e.db'}",
        cache_dir=state_dir / "cache",
        cache_ttl_seconds=60,
        cors_origins="http://127.0.0.1:5173,http://localhost:5173",
        backend_rate_limit_per_minute=2000,
        _env_file=None,
    )
    fake_sdk = _build_mock_sdk()
    app = create_app(
        settings,
        adapter_factory=lambda s: OpenAQAdapter(s, sdk_client_factory=lambda _cfg: fake_sdk),
    )
    uvicorn.run(app, host=args.host, port=args.port, log_level="warning")


if __name__ == "__main__":
    main()
