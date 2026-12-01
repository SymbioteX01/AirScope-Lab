# Security Architecture & Controls — AirScope Lab

## 1. Threat Model Summary

AirScope Lab handles:
- A sensitive user-owned API credential (`OPENAQ_API_KEY`).
- Untrusted upstream metadata strings (station names, provider descriptions, license text).
- User-supplied query filters, date windows, and saved workspace configurations.
- File exports (CSV and PDF).

Primary security risks mitigated by design:
1. **API key leakage** via frontend bundles, error tracebacks, logs, or Git history.
2. **Upstream quota exhaustion / account suspension** via unbounded pagination or uncached UI polling.
3. **Injection & parser abuse** via unvalidated query parameters or CSV formula injection.
4. **Cross-Origin / DoS exposure** via permissive CORS or unthrottled backend endpoints.

---

## 2. Mandatory Controls

### 2.1 Strict Server-Side Secret Isolation
- `OPENAQ_API_KEY` is loaded only inside `backend/app/core/config.py` using `pydantic-settings` and Pydantic `SecretStr`.
- The React/Vite frontend communicates solely with AirScope Lab's FastAPI backend and has **zero** access to `OPENAQ_API_KEY`.
- CI checks (Phase 6/7) will scan for accidental `VITE_OPENAQ_*` variables or hardcoded key patterns.

### 2.2 Log & Error Redaction
- Custom logging filter strips `X-API-Key`, `OPENAQ_API_KEY`, `Authorization`, and `SecretStr` representations from all log records.
- FastAPI exception handlers return structured, safe JSON error envelopes without stack traces or upstream request headers in production.

### 2.3 Input Validation & Query Bounds
- All incoming API payloads and query parameters are validated with Pydantic v2 models:
  - Bounded `limit` and `max_pages`.
  - Validated ISO-8601 date ranges (`date_from <= date_to`, capped span per raw measurement query).
  - Strict enum constraints on aggregation granularity (`measurements`, `hours`, `days`, `years`) and anomaly methods.

### 2.4 Network Timeouts & Rate Limiting
- All OpenAQ SDK calls run with explicit request timeouts (`OPENAQ_TIMEOUT_SECONDS=20`).
- Outbound OpenAQ calls pass through a server-side token-bucket limiter (`OPENAQ_MAX_REQUESTS_PER_MINUTE=50`) and TTL cache.
- Inbound FastAPI endpoints enforce per-client rate limiting (`BACKEND_RATE_LIMIT_PER_MINUTE`) to prevent local/public UI loops from draining OpenAQ quota.
- **Compliance rule:** Never configure or rotate multiple OpenAQ accounts/keys to bypass rate limits.

### 2.5 Export Hardening
- **CSV Export:** Prefix potentially executable leading characters (`=`, `+`, `-`, `@`, `\t`, `\r`) in string metadata fields when appropriate or safely quote fields to prevent spreadsheet formula injection (CWE-1236).
- **PDF Export:** Escape/sanitize all station names, attribution text, and user notes before rendering into PDF templates.

### 2.6 Dependency & Repository Hygiene
- `.env` and local SQLite/cache files are gitignored via `.gitignore`.
- `.env.example` contains placeholders only.
- Automated dependency auditing (`pip-audit` / `npm audit`) planned in CI workflows.
