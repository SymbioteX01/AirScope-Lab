"""Modular OpenAQ API v3 SDK adapter with pagination, retries, caching, and rate limits."""

from __future__ import annotations

import logging
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, date, datetime
from typing import Any, Literal

import openaq
from openaq import OpenAQ
from openaq.core.exceptions import (
    ApiKeyMissingError,
    BadGatewayError,
    BadRequestError,
    ForbiddenError,
    GatewayTimeoutError,
    HTTPRateLimitError,
    IdentifierOutOfBoundsError,
    InvalidParameterError,
    NotAuthorizedError,
    NotFoundError,
    OpenAQError,
    RateLimitError,
    ServerError,
    ServiceUnavailableError,
)
from openaq.core.exceptions import (
    TimeoutError as OpenAQTimeoutError,
)
from openaq.core.exceptions import (
    ValidationError as OpenAQValidationError,
)
from openaq.core.transport import Timeout, Transport

from app.core.config import Settings
from app.core.exceptions import (
    ConfigurationError,
    ResourceNotFoundError,
    UpstreamAPIError,
    UpstreamAuthError,
    UpstreamRateLimitError,
    UpstreamTimeoutError,
    ValidationInputError,
)
from app.core.rate_limit import TokenBucketRateLimiter
from app.ingestion.cache import TTLCache
from app.ingestion.normalization import (
    normalize_latest,
    normalize_license,
    normalize_location,
    normalize_measurement,
    normalize_sensor,
)
from app.ingestion.schemas import (
    LicenseMetadata,
    NormalizedLatestReading,
    NormalizedLocation,
    NormalizedMeasurement,
    NormalizedSensorSummary,
    PaginationMeta,
    ProvenanceMetadata,
)

logger = logging.getLogger("airscope.ingestion")

INDIA_PRESETS: dict[str, dict[str, Any]] = {
    "pune": {
        "iso": "IN",
        "coordinates": (18.5204, 73.8567),
        "radius": 25000,
    },
    "maharashtra": {
        "iso": "IN",
        "bbox": (72.6, 15.6, 80.9, 22.1),
    },
    "india": {
        "iso": "IN",
    },
}

_TRANSIENT_EXCEPTIONS = (
    OpenAQTimeoutError,
    GatewayTimeoutError,
    ServiceUnavailableError,
    BadGatewayError,
    HTTPRateLimitError,
    RateLimitError,
)


@dataclass(slots=True)
class AdapterResult:
    """Internal result carrying normalized items, pagination metadata, and provenance."""

    items: Any
    meta: PaginationMeta
    provenance: ProvenanceMetadata


class OpenAQAdapter:
    """Server-side adapter wrapping the official `openaq` Python SDK."""

    def __init__(
        self,
        settings: Settings,
        *,
        rate_limiter: TokenBucketRateLimiter | None = None,
        cache: TTLCache | None = None,
        sdk_client_factory: Callable[[Settings], Any] | None = None,
    ) -> None:
        self.settings = settings
        self.rate_limiter = rate_limiter or TokenBucketRateLimiter(
            max_per_minute=settings.openaq_max_requests_per_minute
        )
        self.cache = cache or TTLCache(
            cache_dir=settings.cache_dir,
            ttl_seconds=settings.cache_ttl_seconds,
        )
        self._sdk_client_factory = sdk_client_factory or self._default_client_factory
        self._client: Any | None = None

    @staticmethod
    def _default_client_factory(settings: Settings) -> OpenAQ:
        api_key = settings.get_openaq_api_key_secret()
        timeout_sec = settings.openaq_timeout_seconds
        transport = Transport(
            timeout=Timeout(
                timeout=timeout_sec,
                connect=min(5.0, timeout_sec),
                read=timeout_sec,
            )
        )
        return OpenAQ(
            api_key=api_key,
            auto_wait=False,
            _transport=transport,
        )

    def _get_client(self) -> Any:
        if self._client is None:
            if not self.settings.has_openaq_api_key:
                raise ConfigurationError("OPENAQ_API_KEY is not configured on the backend server.")
            try:
                self._client = self._sdk_client_factory(self.settings)
            except ApiKeyMissingError as exc:
                raise ConfigurationError(
                    "OPENAQ_API_KEY is missing or does not match OpenAQ's 64-character format."
                ) from exc
            except ValueError as exc:
                raise ConfigurationError(str(exc)) from exc
        return self._client

    def close(self) -> None:
        """Close the underlying OpenAQ SDK transport if initialized."""
        if self._client is not None and hasattr(self._client, "close"):
            self._client.close()
            self._client = None

    def _execute_sdk_call(self, operation: str, fn: Callable[[], Any]) -> Any:
        """Execute one OpenAQ SDK call with rate limiting, bounded retries, and safe errors."""
        attempts = self.settings.openaq_max_retries + 1
        last_exc: Exception | None = None

        for attempt in range(1, attempts + 1):
            self.rate_limiter.acquire()
            try:
                response = fn()
                headers = getattr(response, "headers", None)
                if headers is not None:
                    self.rate_limiter.update_from_headers(
                        limit=getattr(headers, "x_ratelimit_limit", None),
                        remaining=getattr(headers, "x_ratelimit_remaining", None),
                        used=getattr(headers, "x_ratelimit_used", None),
                        reset_seconds=getattr(headers, "x_ratelimit_reset", None),
                    )
                return response
            except (ApiKeyMissingError, NotAuthorizedError, ForbiddenError) as exc:
                raise UpstreamAuthError(
                    "OpenAQ rejected server-side API authentication or permissions."
                ) from exc
            except NotFoundError as exc:
                raise ResourceNotFoundError(
                    f"OpenAQ resource not found during {operation}."
                ) from exc
            except (
                IdentifierOutOfBoundsError,
                InvalidParameterError,
                BadRequestError,
                OpenAQValidationError,
            ) as exc:
                raise ValidationInputError(f"Invalid OpenAQ query parameter: {exc}") from exc
            except _TRANSIENT_EXCEPTIONS as exc:
                last_exc = exc
                logger.warning(
                    "Transient OpenAQ error on %s (attempt %s/%s): %s",
                    operation,
                    attempt,
                    attempts,
                    type(exc).__name__,
                )
                if attempt < attempts:
                    backoff = min(2.0 * (2 ** (attempt - 1)), 6.0)
                    time.sleep(backoff)
                    continue
                if isinstance(exc, (HTTPRateLimitError, RateLimitError)):
                    raise UpstreamRateLimitError(
                        "OpenAQ upstream rate limit exceeded; please retry shortly."
                    ) from exc
                if isinstance(exc, (OpenAQTimeoutError, GatewayTimeoutError)):
                    raise UpstreamTimeoutError(
                        "OpenAQ upstream request timed out; narrow the date range "
                        "or use 'hours'/'days'."
                    ) from exc
                raise UpstreamAPIError(
                    f"OpenAQ service temporarily unavailable ({type(exc).__name__})."
                ) from exc
            except ServerError as exc:
                raise UpstreamAPIError("OpenAQ upstream server error.") from exc
            except OpenAQError as exc:
                raise UpstreamAPIError(f"OpenAQ SDK error: {type(exc).__name__}") from exc

        raise UpstreamAPIError(f"OpenAQ operation failed: {type(last_exc).__name__}")

    def _build_provenance(
        self,
        *,
        endpoint: str,
        query_params: dict[str, Any],
        retrieved_at_utc: datetime,
        cache_hit: bool,
        pages_fetched: int,
        licenses: list[LicenseMetadata] | None = None,
    ) -> ProvenanceMetadata:
        return ProvenanceMetadata(
            sdk_version=getattr(openaq, "__version__", "unknown"),
            retrieved_at_utc=retrieved_at_utc,
            endpoint=endpoint,
            query_params=query_params,
            cache_hit=cache_hit,
            pages_fetched=pages_fetched,
            rate_limit=self.rate_limiter.snapshot(),
            licenses=licenses or [],
        )

    def _resolve_licenses_safe(self, license_ids: list[int]) -> list[LicenseMetadata]:
        """Resolve license IDs when present; never fail primary query if lookup is unavailable."""
        resolved: list[LicenseMetadata] = []
        seen: set[int] = set()
        for lid in license_ids:
            if lid in seen:
                continue
            seen.add(lid)
            try:
                lic_res = self.get_license(lid)
                resolved.append(lic_res.items)
            except Exception:
                logger.debug("Skipping non-resolved license_id=%s", lid)
        return resolved

    def list_locations(
        self,
        *,
        preset: Literal["pune", "maharashtra", "india"] | None = None,
        iso: str | None = "IN",
        coordinates: tuple[float, float] | None = None,
        radius: int | None = None,
        bbox: tuple[float, float, float, float] | None = None,
        parameters_id: int | list[int] | None = None,
        monitor: bool | None = None,
        mobile: bool | None = None,
        page: int = 1,
        limit: int = 100,
        max_pages: int = 1,
    ) -> AdapterResult:
        """Fetch and normalize OpenAQ locations with India-first defaults and pagination."""
        effective_iso = iso
        effective_coords = coordinates
        effective_radius = radius
        effective_bbox = bbox

        if preset is not None:
            preset_cfg = INDIA_PRESETS[preset]
            effective_iso = preset_cfg.get("iso", effective_iso)
            if effective_coords is None and "coordinates" in preset_cfg:
                effective_coords = preset_cfg["coordinates"]
            if effective_radius is None and "radius" in preset_cfg:
                effective_radius = preset_cfg["radius"]
            if effective_bbox is None and "bbox" in preset_cfg:
                effective_bbox = preset_cfg["bbox"]

        if effective_coords is not None and effective_radius is None:
            effective_radius = 25000
        if effective_coords is not None and effective_bbox is not None:
            raise ValidationInputError("Specify either coordinates/radius or bbox, not both.")

        bounded_max_pages = min(max_pages, self.settings.openaq_max_pages_per_query)
        sdk_kwargs: dict[str, Any] = {
            "page": page,
            "limit": limit,
            "iso": None if (effective_coords or effective_bbox) else effective_iso,
            "coordinates": effective_coords,
            "radius": effective_radius,
            "bbox": effective_bbox,
            "parameters_id": parameters_id,
            "monitor": monitor,
            "mobile": mobile,
        }
        cache_params = {**sdk_kwargs, "max_pages": bounded_max_pages, "preset": preset}
        cache_key = TTLCache.build_key("locations.list", cache_params)
        cached = self.cache.get(cache_key)
        if cached is not None:
            items = [NormalizedLocation.model_validate(item) for item in cached["items"]]
            meta = PaginationMeta.model_validate(cached["meta"])
            prov = ProvenanceMetadata.model_validate(cached["provenance"])
            prov.cache_hit = True
            return AdapterResult(items=items, meta=meta, provenance=prov)

        client = self._get_client()
        retrieved_at = datetime.now(UTC)
        all_locations: list[NormalizedLocation] = []
        pages_fetched = 0
        found: int | str | None = None
        truncated = False

        for offset in range(bounded_max_pages):
            current_page = page + offset
            call_kwargs = {k: v for k, v in sdk_kwargs.items() if v is not None}
            call_kwargs["page"] = current_page
            response = self._execute_sdk_call(
                "locations.list",
                lambda kw=call_kwargs: client.locations.list(**kw),
            )
            pages_fetched += 1
            batch = [
                normalize_location(loc, retrieved_at_utc=retrieved_at)
                for loc in (getattr(response, "results", None) or [])
            ]
            all_locations.extend(batch)
            meta_obj = getattr(response, "meta", None)
            if meta_obj is not None and found is None:
                found = getattr(meta_obj, "found", None)
            if len(batch) < limit:
                break
            if isinstance(found, int) and len(all_locations) >= found:
                break
            if offset == bounded_max_pages - 1:
                truncated = True

        license_ids = [lid for loc in all_locations for lid in loc.license_ids]
        licenses = self._resolve_licenses_safe(license_ids)
        meta = PaginationMeta(
            page=page,
            limit=limit,
            found=found,
            returned=len(all_locations),
            pages_fetched=pages_fetched,
            truncated=truncated,
        )
        provenance = self._build_provenance(
            endpoint="/v3/locations",
            query_params={k: v for k, v in cache_params.items() if v is not None},
            retrieved_at_utc=retrieved_at,
            cache_hit=False,
            pages_fetched=pages_fetched,
            licenses=licenses,
        )
        self.cache.set(
            cache_key,
            {
                "items": [item.model_dump(mode="json") for item in all_locations],
                "meta": meta.model_dump(mode="json"),
                "provenance": provenance.model_dump(mode="json"),
            },
        )
        return AdapterResult(items=all_locations, meta=meta, provenance=provenance)

    def get_location(self, location_id: int) -> AdapterResult:
        """Fetch a single location by ID."""
        cache_key = TTLCache.build_key("locations.get", {"location_id": location_id})
        cached = self.cache.get(cache_key)
        if cached is not None:
            prov = ProvenanceMetadata.model_validate(cached["provenance"])
            prov.cache_hit = True
            return AdapterResult(
                items=NormalizedLocation.model_validate(cached["item"]),
                meta=None,  # type: ignore[arg-type]
                provenance=prov,
            )

        client = self._get_client()
        retrieved_at = datetime.now(UTC)
        response = self._execute_sdk_call(
            "locations.get",
            lambda: client.locations.get(locations_id=location_id),
        )
        results = getattr(response, "results", None) or []
        if not results:
            raise ResourceNotFoundError(f"Location {location_id} not found.")
        item = normalize_location(results[0], retrieved_at_utc=retrieved_at)
        licenses = self._resolve_licenses_safe(item.license_ids)
        provenance = self._build_provenance(
            endpoint=f"/v3/locations/{location_id}",
            query_params={"locations_id": location_id},
            retrieved_at_utc=retrieved_at,
            cache_hit=False,
            pages_fetched=1,
            licenses=licenses,
        )
        self.cache.set(
            cache_key,
            {
                "item": item.model_dump(mode="json"),
                "provenance": provenance.model_dump(mode="json"),
            },
        )
        return AdapterResult(items=item, meta=None, provenance=provenance)  # type: ignore[arg-type]

    def get_location_sensors(self, location_id: int) -> AdapterResult:
        """Fetch all sensors registered at a monitoring location."""
        cache_key = TTLCache.build_key("locations.sensors", {"location_id": location_id})
        cached = self.cache.get(cache_key)
        if cached is not None:
            prov = ProvenanceMetadata.model_validate(cached["provenance"])
            prov.cache_hit = True
            return AdapterResult(
                items=[NormalizedSensorSummary.model_validate(x) for x in cached["items"]],
                meta=PaginationMeta.model_validate(cached["meta"]),
                provenance=prov,
            )

        client = self._get_client()
        retrieved_at = datetime.now(UTC)
        response = self._execute_sdk_call(
            "locations.sensors",
            lambda: client.locations.sensors(locations_id=location_id),
        )
        items = [normalize_sensor(s) for s in (getattr(response, "results", None) or [])]
        meta = PaginationMeta(
            page=1, limit=len(items) or 100, found=len(items), returned=len(items)
        )
        provenance = self._build_provenance(
            endpoint=f"/v3/locations/{location_id}/sensors",
            query_params={"locations_id": location_id},
            retrieved_at_utc=retrieved_at,
            cache_hit=False,
            pages_fetched=1,
        )
        self.cache.set(
            cache_key,
            {
                "items": [x.model_dump(mode="json") for x in items],
                "meta": meta.model_dump(mode="json"),
                "provenance": provenance.model_dump(mode="json"),
            },
        )
        return AdapterResult(items=items, meta=meta, provenance=provenance)

    def get_location_latest(self, location_id: int) -> AdapterResult:
        """Fetch latest readings for all sensors at a location."""
        cache_key = TTLCache.build_key("locations.latest", {"location_id": location_id})
        cached = self.cache.get(cache_key)
        if cached is not None:
            prov = ProvenanceMetadata.model_validate(cached["provenance"])
            prov.cache_hit = True
            return AdapterResult(
                items=[NormalizedLatestReading.model_validate(x) for x in cached["items"]],
                meta=PaginationMeta.model_validate(cached["meta"]),
                provenance=prov,
            )

        client = self._get_client()
        retrieved_at = datetime.now(UTC)
        response = self._execute_sdk_call(
            "locations.latest",
            lambda: client.locations.latest(locations_id=location_id),
        )
        items = [normalize_latest(r) for r in (getattr(response, "results", None) or [])]
        meta = PaginationMeta(
            page=1, limit=len(items) or 100, found=len(items), returned=len(items)
        )
        provenance = self._build_provenance(
            endpoint=f"/v3/locations/{location_id}/latest",
            query_params={"locations_id": location_id},
            retrieved_at_utc=retrieved_at,
            cache_hit=False,
            pages_fetched=1,
        )
        self.cache.set(
            cache_key,
            {
                "items": [x.model_dump(mode="json") for x in items],
                "meta": meta.model_dump(mode="json"),
                "provenance": provenance.model_dump(mode="json"),
            },
        )
        return AdapterResult(items=items, meta=meta, provenance=provenance)

    def get_sensor(self, sensor_id: int) -> AdapterResult:
        """Fetch metadata and lifetime summary for a single sensor."""
        cache_key = TTLCache.build_key("sensors.get", {"sensor_id": sensor_id})
        cached = self.cache.get(cache_key)
        if cached is not None:
            prov = ProvenanceMetadata.model_validate(cached["provenance"])
            prov.cache_hit = True
            return AdapterResult(
                items=NormalizedSensorSummary.model_validate(cached["item"]),
                meta=None,  # type: ignore[arg-type]
                provenance=prov,
            )

        client = self._get_client()
        retrieved_at = datetime.now(UTC)
        response = self._execute_sdk_call(
            "sensors.get",
            lambda: client.sensors.get(sensors_id=sensor_id),
        )
        results = getattr(response, "results", None) or []
        if not results:
            raise ResourceNotFoundError(f"Sensor {sensor_id} not found.")
        item = normalize_sensor(results[0])
        provenance = self._build_provenance(
            endpoint=f"/v3/sensors/{sensor_id}",
            query_params={"sensors_id": sensor_id},
            retrieved_at_utc=retrieved_at,
            cache_hit=False,
            pages_fetched=1,
        )
        self.cache.set(
            cache_key,
            {
                "item": item.model_dump(mode="json"),
                "provenance": provenance.model_dump(mode="json"),
            },
        )
        return AdapterResult(items=item, meta=None, provenance=provenance)  # type: ignore[arg-type]

    def list_measurements(
        self,
        *,
        sensor_id: int,
        data: Literal["measurements", "hours", "days", "years"] = "hours",
        rollup: Literal[
            "hourly",
            "daily",
            "monthly",
            "yearly",
            "hourofday",
            "dayofweek",
            "monthofyear",
        ]
        | None = None,
        datetime_from: datetime | None = None,
        datetime_to: datetime | None = None,
        date_from: date | None = None,
        date_to: date | None = None,
        page: int = 1,
        limit: int = 1000,
        max_pages: int = 1,
    ) -> AdapterResult:
        """Fetch and normalize sensor measurements with bounded pagination and caching."""
        if data in ("measurements", "hours"):
            if date_from is not None or date_to is not None:
                raise ValidationInputError(
                    f"Use datetime_from/datetime_to (not date_from/date_to) for data='{data}'."
                )
            if datetime_from and datetime_to and datetime_from >= datetime_to:
                raise ValidationInputError(
                    "datetime_from must be strictly earlier than datetime_to."
                )
        else:
            if datetime_from is not None or datetime_to is not None:
                raise ValidationInputError(
                    f"Use date_from/date_to (not datetime_from/datetime_to) for data='{data}'."
                )
            if date_from and date_to and date_from >= date_to:
                raise ValidationInputError("date_from must be strictly earlier than date_to.")

        bounded_max_pages = min(max_pages, self.settings.openaq_max_pages_per_query)
        sdk_kwargs: dict[str, Any] = {
            "sensors_id": sensor_id,
            "data": data,
            "rollup": rollup,
            "datetime_from": datetime_from,
            "datetime_to": datetime_to,
            "date_from": date_from,
            "date_to": date_to,
            "limit": limit,
        }
        cache_params = {**sdk_kwargs, "page": page, "max_pages": bounded_max_pages}
        cache_key = TTLCache.build_key("measurements.list", cache_params)
        cached = self.cache.get(cache_key)
        if cached is not None:
            prov = ProvenanceMetadata.model_validate(cached["provenance"])
            prov.cache_hit = True
            return AdapterResult(
                items=[NormalizedMeasurement.model_validate(x) for x in cached["items"]],
                meta=PaginationMeta.model_validate(cached["meta"]),
                provenance=prov,
            )

        client = self._get_client()
        retrieved_at = datetime.now(UTC)
        all_items: list[NormalizedMeasurement] = []
        pages_fetched = 0
        found: int | str | None = None
        truncated = False

        for offset in range(bounded_max_pages):
            current_page = page + offset
            call_kwargs = {k: v for k, v in sdk_kwargs.items() if v is not None}
            call_kwargs["page"] = current_page
            response = self._execute_sdk_call(
                "measurements.list",
                lambda kw=call_kwargs: client.measurements.list(**kw),
            )
            pages_fetched += 1
            batch = [
                normalize_measurement(item) for item in (getattr(response, "results", None) or [])
            ]
            all_items.extend(batch)
            meta_obj = getattr(response, "meta", None)
            if meta_obj is not None and found is None:
                found = getattr(meta_obj, "found", None)
            if len(batch) < limit:
                break
            if isinstance(found, int) and len(all_items) >= found:
                break
            if offset == bounded_max_pages - 1:
                truncated = True

        meta = PaginationMeta(
            page=page,
            limit=limit,
            found=found,
            returned=len(all_items),
            pages_fetched=pages_fetched,
            truncated=truncated,
        )
        provenance = self._build_provenance(
            endpoint=f"/v3/sensors/{sensor_id}/{data}",
            query_params={k: v for k, v in cache_params.items() if v is not None},
            retrieved_at_utc=retrieved_at,
            cache_hit=False,
            pages_fetched=pages_fetched,
        )
        self.cache.set(
            cache_key,
            {
                "items": [x.model_dump(mode="json") for x in all_items],
                "meta": meta.model_dump(mode="json"),
                "provenance": provenance.model_dump(mode="json"),
            },
        )
        return AdapterResult(items=all_items, meta=meta, provenance=provenance)

    def list_licenses(self, *, page: int = 1, limit: int = 100) -> AdapterResult:
        """Fetch OpenAQ `/v3/licenses` metadata."""
        cache_key = TTLCache.build_key("licenses.list", {"page": page, "limit": limit})
        cached = self.cache.get(cache_key)
        if cached is not None:
            prov = ProvenanceMetadata.model_validate(cached["provenance"])
            prov.cache_hit = True
            return AdapterResult(
                items=[LicenseMetadata.model_validate(x) for x in cached["items"]],
                meta=PaginationMeta.model_validate(cached["meta"]),
                provenance=prov,
            )

        client = self._get_client()
        retrieved_at = datetime.now(UTC)
        response = self._execute_sdk_call(
            "licenses.list",
            lambda: client.licenses.list(page=page, limit=limit),
        )
        items = [normalize_license(lic) for lic in (getattr(response, "results", None) or [])]
        meta_obj = getattr(response, "meta", None)
        meta = PaginationMeta(
            page=page,
            limit=limit,
            found=getattr(meta_obj, "found", len(items)) if meta_obj is not None else len(items),
            returned=len(items),
            pages_fetched=1,
            truncated=False,
        )
        provenance = self._build_provenance(
            endpoint="/v3/licenses",
            query_params={"page": page, "limit": limit},
            retrieved_at_utc=retrieved_at,
            cache_hit=False,
            pages_fetched=1,
            licenses=items,
        )
        self.cache.set(
            cache_key,
            {
                "items": [x.model_dump(mode="json") for x in items],
                "meta": meta.model_dump(mode="json"),
                "provenance": provenance.model_dump(mode="json"),
            },
        )
        return AdapterResult(items=items, meta=meta, provenance=provenance)

    def get_license(self, license_id: int) -> AdapterResult:
        """Fetch a single license definition by ID."""
        cache_key = TTLCache.build_key("licenses.get", {"license_id": license_id})
        cached = self.cache.get(cache_key)
        if cached is not None:
            prov = ProvenanceMetadata.model_validate(cached["provenance"])
            prov.cache_hit = True
            return AdapterResult(
                items=LicenseMetadata.model_validate(cached["item"]),
                meta=None,  # type: ignore[arg-type]
                provenance=prov,
            )

        client = self._get_client()
        retrieved_at = datetime.now(UTC)
        response = self._execute_sdk_call(
            "licenses.get",
            lambda: client.licenses.get(licenses_id=license_id),
        )
        results = getattr(response, "results", None) or []
        if not results:
            raise ResourceNotFoundError(f"License {license_id} not found.")
        item = normalize_license(results[0])
        provenance = self._build_provenance(
            endpoint=f"/v3/licenses/{license_id}",
            query_params={"licenses_id": license_id},
            retrieved_at_utc=retrieved_at,
            cache_hit=False,
            pages_fetched=1,
            licenses=[item],
        )
        self.cache.set(
            cache_key,
            {
                "item": item.model_dump(mode="json"),
                "provenance": provenance.model_dump(mode="json"),
            },
        )
        return AdapterResult(items=item, meta=None, provenance=provenance)  # type: ignore[arg-type]
