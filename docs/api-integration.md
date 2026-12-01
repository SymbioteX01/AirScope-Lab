# OpenAQ API v3 Integration Specification

## 1. Official SDK & Terms Compliance

AirScope Lab communicates with the OpenAQ API v3 (`https://docs.openaq.org/`) **exclusively** through the official [`openaq` Python SDK](https://github.com/openaq/openaq-python) (Apache-2.0).

We strictly comply with [OpenAQ Terms of Use](https://docs.openaq.org/about/terms):
- Authenticated via a single server-side `OPENAQ_API_KEY` (`X-API-Key` header managed by the SDK).
- Never bypasses rate limits with multiple accounts or keys.
- Never scrapes OpenAQ Explorer or recreates its consumer map experience.
- Preserves source attribution and `/v3/licenses` governance metadata on every ingested dataset.

---

## 2. Resource Hierarchy Used by AirScope Lab

OpenAQ API v3 separates physical stations from individual pollutant instruments:

1. **Locations (`client.locations.list`, `client.locations.get`)**
   - Physical monitoring stations filtered by country (`iso="IN"`), bounding box, radius coordinates (e.g., Pune region), or parameter IDs.
   - Captures station ID, name, coordinates, provider/owner metadata, `datetime_first`, `datetime_last`, and `licenses`.
2. **Sensors (`client.locations.sensors`, `client.sensors.get`)**
   - Individual parameter channels at a location (e.g., `pm25`, `pm10`, `no2`, `so2`, `o3`, `co`).
   - Exposes reporting unit, parameter metadata, and sensor-level temporal coverage.
3. **Measurements & Aggregations (`client.measurements.list`)**
   - Supports `data="measurements"` (raw), `data="hours"`, `data="days"`, and `data="years"` for a given `sensors_id` bounded by `date_from` and `date_to`.
   - **Query Discipline:** Following OpenAQ documentation guidance, broad historical queries default to pre-aggregated routes (`hours` or `days`) with explicit date bounds to avoid `HTTP 408 Request Timeout` errors on raw endpoints.
4. **Licenses (`client.licenses.list`, `client.licenses.get`)**
   - Resolves dataset licensing flags:
     - `attributionRequired`
     - `commercialUseAllowed`
     - `modificationAllowed`
     - `redistributionAllowed`

---

## 3. Pagination, Normalization & Validation

- **Pagination:** Controlled page iteration with a hard configurable maximum page cap per request (`MAX_PAGES_PER_QUERY`) so a single UI action cannot exhaust the user's API quota.
- **Pydantic Validation:** Every SDK response model is mapped into strict AirScope Lab schemas (`NormalizedLocation`, `NormalizedSensor`, `NormalizedMeasurement`, `LicenseRecord`) rejecting malformed coordinates or non-parseable timestamps while logging audit counts.
- **Timestamp Normalization:**
  - All timestamps are parsed into timezone-aware UTC (`datetime` with `timezone.utc`).
  - Local timestamp offsets (e.g., `Asia/Kolkata`, UTC+05:30) are retained as display metadata when provided, while all interval math, gap detection, and deduplication run in UTC to prevent DST or offset ambiguity.
- **Unit Normalization:**
  - Original reported unit and value are always preserved (`raw_value`, `raw_unit`).
  - Standard conversions (e.g., `mg/m³` ↔ `µg/m³` where chemically unambiguous without temperature/pressure assumptions) are recorded in `normalized_value` and `normalized_unit`, with conversion notes attached to provenance metadata. Cross-basis mass/molar conversions (`ppm` ↔ `µg/m³`) are **not** silently guessed without verified meteorological state.

---

## 4. Rate Limiting, Caching & Error Handling

- **Rate Limits:** OpenAQ API v3 standard tier allows **60 requests/minute**. AirScope Lab configures a conservative client-side token bucket (`OPENAQ_MAX_REQUESTS_PER_MINUTE=50` by default).
- **Header Inspection:** Responses are inspected for `x_ratelimit_limit`, `x_ratelimit_used`, `x_ratelimit_remaining`, and `x_ratelimit_reset`. When remaining quota drops below a safety threshold, requests pause or serve cached data with a freshness badge.
- **Response Caching:** Deterministic cache keys (`endpoint + normalized params`) stored with configurable TTL (`CACHE_TTL_SECONDS`, default 900s for discovery, longer for closed historical windows) eliminate redundant upstream calls.
- **Resilient Error Mapping:**
  - `401 / 403`: Surface safe configuration error (never echo key).
  - `408 / 504`: Advise narrower date window or `hours`/`days` aggregation.
  - `429`: Exponential backoff respecting `x_ratelimit_reset`, bounded retries.
  - Timeouts: Strict `OPENAQ_TIMEOUT_SECONDS` (default 20s) on all upstream calls.
