# Security Policy

## Scope & Security Posture

AirScope Lab processes public environmental monitoring data using a private user-supplied `OPENAQ_API_KEY`. Protecting that credential, preventing abuse of upstream API quotas, and guaranteeing input safety across the FastAPI backend and React frontend are top priorities.

## Mandatory Security Controls

1. **Server-Side Credential Isolation**
   - `OPENAQ_API_KEY` is read exclusively by the Python backend via environment variables.
   - The React/Vite frontend never receives, stores, or transmits `OPENAQ_API_KEY`.
   - No `VITE_*` variable may contain secrets or credentials.

2. **Secret Hygiene & Log Redaction**
   - `.env` and `.env.*` (except `.env.example`) are excluded via `.gitignore`.
   - Structured loggers and error handlers must redact `X-API-Key`, `OPENAQ_API_KEY`, and authorization headers before emitting logs or returning HTTP error payloads.

3. **Rate-Limit & Quota Protection**
   - Backend requests to OpenAQ API v3 enforce configurable request timeouts, bounded query ranges, response caching, and token-bucket rate limiting below OpenAQ's 60 requests/minute standard tier.
   - HTTP `429` responses and `x_ratelimit_remaining` headers trigger graceful backoff rather than retries in tight loops.
   - Multiple accounts or keys must **never** be rotated to evade OpenAQ rate limits.

4. **Input Validation & Safe Serialization**
   - All FastAPI route parameters, query filters, and workspace payloads are strictly validated with Pydantic schemas.
   - CSV and PDF export generators sanitize cell values (e.g., mitigating CSV formula injection) and escape untrusted metadata strings.

## Reporting a Vulnerability

If you discover a security vulnerability in AirScope Lab:

1. **Do not** open a public GitHub issue with exploit details or exposed secrets.
2. Contact the maintainer (**SymbioteX01**) privately via GitHub Security Advisories (Private Vulnerability Reporting) on the repository.
3. Include steps to reproduce, affected files/versions, and potential impact.

We aim to acknowledge reports within 72 hours and coordinate a fix before public disclosure.
