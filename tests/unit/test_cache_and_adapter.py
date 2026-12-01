"""Unit tests for TTL cache and mocked OpenAQ SDK adapter behavior."""

from __future__ import annotations

import time
from datetime import UTC, date, datetime
from pathlib import Path
from types import SimpleNamespace

import pytest
from app.core.config import Settings
from app.core.exceptions import (
    ConfigurationError,
    ResourceNotFoundError,
    UpstreamAuthError,
    UpstreamRateLimitError,
    ValidationInputError,
)
from app.core.rate_limit import TokenBucketRateLimiter
from app.ingestion.cache import TTLCache
from app.ingestion.client import OpenAQAdapter
from openaq.core.exceptions import (
    HTTPRateLimitError,
    NotAuthorizedError,
    NotFoundError,
)
from openaq.core.exceptions import (
    TimeoutError as OpenAQTimeoutError,
)

TEST_HEX_KEY = "b" * 64


def _make_location_dict(loc_id: int, name: str = "Pune Station") -> dict:
    return {
        "id": loc_id,
        "name": name,
        "locality": "Pune",
        "timezone": "Asia/Kolkata",
        "country": {"id": 9, "code": "IN", "name": "India"},
        "owner": {"id": 1, "name": "MPCB"},
        "provider": {"id": 2, "name": "CPCB"},
        "is_mobile": False,
        "is_monitor": True,
        "instruments": [],
        "sensors": [],
        "coordinates": {"latitude": 18.52, "longitude": 73.85},
        "bounds": None,
        "distance": None,
        "datetime_first": {"utc": "2024-01-01T00:00:00Z", "local": "2024-01-01T05:30:00+05:30"},
        "datetime_last": {"utc": "2026-11-01T00:00:00Z", "local": "2026-11-01T05:30:00+05:30"},
    }


def _make_measurement_dict(ts_utc: str, value: float | None) -> dict:
    return {
        "period": {
            "label": "1hour",
            "interval": "01:00:00",
            "datetime_from": {"utc": ts_utc, "local": ts_utc},
            "datetime_to": {"utc": ts_utc, "local": ts_utc},
        },
        "value": value,
        "parameter": {"id": 2, "name": "pm25", "units": "µg/m³", "display_name": "PM2.5"},
        "coverage": None,
        "summary": None,
    }


def test_ttl_cache_persists_and_expires(tmp_path: Path) -> None:
    cache = TTLCache(cache_dir=tmp_path, ttl_seconds=1)
    key = TTLCache.build_key("locations.list", {"iso": "IN", "page": 1})
    cache.set(key, {"items": [1, 2, 3]})
    assert cache.get(key) == {"items": [1, 2, 3]}

    time.sleep(1.1)
    assert cache.get(key) is None


def test_adapter_requires_api_key_without_leaking_secrets(tmp_path: Path) -> None:
    settings = Settings(openaq_api_key=None, cache_dir=tmp_path, _env_file=None)
    adapter = OpenAQAdapter(settings)
    with pytest.raises(ConfigurationError, match="OPENAQ_API_KEY is not configured"):
        adapter.list_locations(preset="pune")


def test_adapter_pagination_and_cache_hit(tmp_path: Path) -> None:
    calls = {"locations_list": 0}

    class _FakeLocations:
        def list(self, **kwargs):
            calls["locations_list"] += 1
            page = kwargs.get("page", 1)
            headers = SimpleNamespace(
                x_ratelimit_limit=60,
                x_ratelimit_remaining=55,
                x_ratelimit_used=5,
                x_ratelimit_reset=42,
            )
            if page == 1:
                return SimpleNamespace(
                    results=[_make_location_dict(1), _make_location_dict(2)],
                    meta=SimpleNamespace(found=3, page=1, limit=2),
                    headers=headers,
                )
            return SimpleNamespace(
                results=[_make_location_dict(3)],
                meta=SimpleNamespace(found=3, page=2, limit=2),
                headers=headers,
            )

    fake_client = SimpleNamespace(locations=_FakeLocations(), close=lambda: None)
    settings = Settings(
        openaq_api_key=TEST_HEX_KEY,
        cache_dir=tmp_path,
        cache_ttl_seconds=300,
        _env_file=None,
    )
    adapter = OpenAQAdapter(settings, sdk_client_factory=lambda _s: fake_client)

    res1 = adapter.list_locations(preset="pune", page=1, limit=2, max_pages=3)
    assert len(res1.items) == 3
    assert res1.meta.pages_fetched == 2
    assert res1.meta.truncated is False
    assert res1.provenance.cache_hit is False
    assert res1.provenance.rate_limit["upstream_remaining"] == 55
    assert calls["locations_list"] == 2

    # Second identical query must hit TTL cache and make zero additional SDK calls
    res2 = adapter.list_locations(preset="pune", page=1, limit=2, max_pages=3)
    assert len(res2.items) == 3
    assert res2.provenance.cache_hit is True
    assert calls["locations_list"] == 2


def test_adapter_retries_transient_timeout_then_succeeds(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("app.ingestion.client.time.sleep", lambda _s: None)
    attempts = {"count": 0}

    class _FakeSensors:
        def get(self, sensors_id: int):
            attempts["count"] += 1
            if attempts["count"] == 1:
                raise OpenAQTimeoutError("transient timeout")
            return SimpleNamespace(
                results=[
                    {
                        "id": sensors_id,
                        "name": "pm25",
                        "parameter": {"id": 2, "name": "pm25", "units": "µg/m³"},
                    }
                ],
                headers=None,
            )

    fake_client = SimpleNamespace(sensors=_FakeSensors(), close=lambda: None)
    settings = Settings(
        openaq_api_key=TEST_HEX_KEY,
        openaq_max_retries=2,
        cache_dir=tmp_path,
        cache_ttl_seconds=0,
        _env_file=None,
    )
    adapter = OpenAQAdapter(settings, sdk_client_factory=lambda _s: fake_client)
    res = adapter.get_sensor(501)
    assert attempts["count"] == 2
    assert res.items.id == 501


def test_adapter_maps_rate_limit_auth_and_not_found_errors(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("app.ingestion.client.time.sleep", lambda _s: None)

    class _FakeLicenses:
        def list(self, **_kwargs):
            raise HTTPRateLimitError("429 too many requests")

        def get(self, licenses_id: int):
            if licenses_id == 401:
                raise NotAuthorizedError("bad key")
            raise NotFoundError("not found")

    fake_client = SimpleNamespace(licenses=_FakeLicenses(), close=lambda: None)
    settings = Settings(
        openaq_api_key=TEST_HEX_KEY,
        openaq_max_retries=1,
        cache_dir=tmp_path,
        cache_ttl_seconds=0,
        _env_file=None,
    )
    adapter = OpenAQAdapter(
        settings,
        rate_limiter=TokenBucketRateLimiter(max_per_minute=60),
        sdk_client_factory=lambda _s: fake_client,
    )

    with pytest.raises(UpstreamRateLimitError):
        adapter.list_licenses()
    with pytest.raises(UpstreamAuthError):
        adapter.get_license(401)
    with pytest.raises(ResourceNotFoundError):
        adapter.get_license(999)


def test_adapter_validates_measurement_date_parameter_combinations(tmp_path: Path) -> None:
    fake_client = SimpleNamespace(
        measurements=SimpleNamespace(
            list=lambda **_kw: SimpleNamespace(
                results=[_make_measurement_dict("2026-11-01T00:00:00Z", 42.5)],
                meta=SimpleNamespace(found=1),
                headers=None,
            )
        ),
        close=lambda: None,
    )
    settings = Settings(
        openaq_api_key=TEST_HEX_KEY,
        cache_dir=tmp_path,
        cache_ttl_seconds=0,
        _env_file=None,
    )
    adapter = OpenAQAdapter(settings, sdk_client_factory=lambda _s: fake_client)

    with pytest.raises(ValidationInputError, match="datetime_from/datetime_to"):
        adapter.list_measurements(
            sensor_id=501,
            data="hours",
            date_from=date(2026, 11, 1),
        )

    with pytest.raises(ValidationInputError, match="date_from/date_to"):
        adapter.list_measurements(
            sensor_id=501,
            data="days",
            datetime_from=datetime(2026, 11, 1, tzinfo=UTC),
        )

    ok = adapter.list_measurements(
        sensor_id=501,
        data="hours",
        datetime_from=datetime(2026, 11, 1, 0, 0, tzinfo=UTC),
        datetime_to=datetime(2026, 11, 1, 12, 0, tzinfo=UTC),
    )
    assert len(ok.items) == 1
    assert ok.items[0].normalized_value == 42.5
