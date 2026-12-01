# AirScope Lab

**An independent, open-source environmental data-quality auditing, statistical anomaly screening, and reproducible research workbench powered by the official OpenAQ v3 API.**

[![CI Pipeline](https://github.com/SymbioteX01/AirScope-Lab/actions/workflows/ci.yml/badge.svg)](https://github.com/SymbioteX01/AirScope-Lab/actions/workflows/ci.yml)
[![License: Apache 2.0](https://img.shields.io/badge/License-Apache%202.0-blue.svg)](LICENSE)
[![Live App](https://img.shields.io/badge/Live%20App-Render%20Static%20Site-22D3EE)](https://airscope-lab-web.onrender.com)
[![Backend API](https://img.shields.io/badge/API%20Health-FastAPI-34D399)](https://airscope-lab-api.onrender.com/api/v1/health)

> **Independence & Attribution Notice:** AirScope Lab is an independent complementary research workbench built by **SymbioteX01**. It is **not** affiliated with, sponsored by, or endorsed by OpenAQ, CPCB, or MPCB, nor does it replicate OpenAQ Explorer. All environmental data retrieved through the official OpenAQ API v3 and [`openaq` Python SDK](https://github.com/openaq/openaq-python) remains governed by its original provider licenses and the [OpenAQ Terms of Use](https://docs.openaq.org/about/terms).

---

## Live Demo

| Surface | URL | Status & Notes |
| :--- | :--- | :--- |
| **Live Web Workbench** | [https://airscope-lab-web.onrender.com](https://airscope-lab-web.onrender.com) | Public Render Static Site (Vite production bundle) |
| **Backend Health Check** | [https://airscope-lab-api.onrender.com/api/v1/health](https://airscope-lab-api.onrender.com/api/v1/health) | Public Render Python Web Service (`FastAPI` + `PostgreSQL`) |
| **Interactive API Docs** | [https://airscope-lab-api.onrender.com/docs](https://airscope-lab-api.onrender.com/docs) | Swagger / OpenAPI v3 interactive schema explorer |
| **GitHub Repository** | [https://github.com/SymbioteX01/AirScope-Lab](https://github.com/SymbioteX01/AirScope-Lab) | Source code, test suites, CI workflows, and Render Blueprint |

> **Free-Tier Hosting Notice:** The public demo runs on **Render Free Tier** services. The FastAPI backend automatically spins down after ~15 minutes of inactivity (expect a **30–60 second cold start** when waking), free container disks are ephemeral, and Render's free PostgreSQL database **expires 30 days after creation**. This deployment is intended for public evaluation and demonstration rather than permanent production hosting.

---

## Overview & Problem Statement

Air-quality monitoring feeds frequently suffer from silent sampling gaps, irregular cadence, duplicate timestamps, unit mismatches (`mg/m³` vs. `µg/m³`), unverified extreme readings, and ambiguous missing-vs-zero semantics. Standard consumer air-quality maps obscure these issues behind interpolated heatmaps or unattributed summary scores.

**AirScope Lab** takes a data-engineering-first approach:
- **Audit before interpreting:** Every series is profiled for completeness, cadence regularity, duplicates, invalid timestamps, and suspicious values before trends or anomalies are plotted.
- **Preserve scientific integrity:** Explicit `0.0` measurements are preserved as valid zeros (`is_zero=true, is_missing=false`) rather than conflated with missing observations (`NaN` / absent intervals). Missing intervals are never silently interpolated, and official CPCB AQI indices are never fabricated.
- **Keep experiments reproducible:** Saved research workspaces, immutable run snapshots, pinned measurement manifests (`research_run_measurements`), and verifiable CSV/PDF exports ensure published numbers remain traceable to exact OpenAQ query windows and provider licenses.
- **India-first discovery:** Station workflows start with Pune, Maharashtra, and wider India monitoring networks while remaining compatible with any OpenAQ v3 location.

---

## Key Features & Research Capabilities

1. **Official OpenAQ v3 Ingestion Engine (`backend/app/ingestion`)**
   - Uses the official `openaq` Python SDK (`openaq>=1.0.0,<2.0.0`) strictly server-side.
   - Bounded pagination, configurable request timeouts, TTL filesystem/memory caching, bounded retries, and token-bucket rate limiting respecting `x_ratelimit_*` headers and HTTP `429` backoff.
   - Resolves and stores `/v3/licenses` metadata (`attributionRequired`, `commercialUseAllowed`, `modificationAllowed`, `redistributionAllowed`).

2. **5-Dimension Data Quality Auditor (`backend/app/quality`)**
   - Evaluates **Completeness (`0.35`)**, **Temporal Regularity (`0.20`)**, **Uniqueness (`0.15`)**, **Validity (`0.20`)**, and **Consistency & Freshness (`0.10`)**.
   - Reports exact issue counts, contiguous time-gap intervals, median/P10/P90 cadence diagnostics, and configurable scoring weights.

3. **Non-Diagnostic Statistical Anomaly Screening (`backend/app/anomalies`)**
   - Runs **Tukey IQR**, **Classical Z-score**, **Iglewicz–Hoaglin Modified Z-score (MAD)**, and **Centered Rolling Deviation** side by side.
   - Outputs every flagged point strictly as `statistical_flag_requires_investigation` so severe pollution spikes are never silently deleted or mislabeled as confirmed sensor failures.

4. **Historical Trend & Distribution Analytics (`backend/app/analytics`)**
   - Computes hourly, daily, and monthly bucketed summaries (`mean`, `median`, `min`, `max`, `std`, quantiles `P10`–`P95`), OLS linear trend slopes (`per day`, `R²`), and baseline-vs-recent period comparisons across **UTC** and **IST (`Asia/Kolkata`)**.

5. **Reproducible Workspaces, Pinned Runs & Exports (`backend/app/workspace`, `backend/app/reporting`)**
   - Persists reusable workspace configurations (`research_workspaces`) and immutable point-in-time run records (`research_runs`).
   - Pins each run to exact persisted measurements via `research_run_measurements` (migration `0003`) without duplicating raw rows, guaranteeing immutable CSV re-exports with `X-AirScope-Snapshot-Integrity` reporting.
   - Generates CWE-1236 formula-safe CSV exports and multi-page **ReportLab PDF** research reports with embedded vector trend plots, XML-escaped metadata, and full provider attribution.

6. **AI-Ready Research Interfaces (`backend/app/ai`, Disabled by Default)**
   - Exposes credential-free, strictly grounded `ResearchContext` and `StructuredAnalysisRepresentation` interfaces (`AI_ENABLED=false` and `AI_PROVIDER=none` by default). No external AI calls occur unless explicitly enabled by an operator.

---

## Workbench Views & UI Preview

AirScope Lab features a responsive dark/light scientific React workbench (`frontend/src/views/`) with tabular numerics, global **UTC / IST (`+05:30`)** switching, mobile navigation drawer support, and code-split route loading:

1. **Overview** — Live API readiness, PostgreSQL/SQLite status, Pune monitoring overview, and active sensor quick preview.
2. **Explore Stations** — India-first presets (`Pune (25km)`, `Maharashtra`, `India (IN)`, `Custom ISO`), monitor/mobile filtering, coordinates, freshness, and `/v3/licenses` inspection.
3. **Sensor Workbench** — Raw vs. normalized measurement inspection, valid zero vs. missing row badges, provenance panel, ingestion & deduplication trigger, and CSV export.
4. **Data Quality** — Weighted quality score, per-dimension sub-scores, gap intervals, issue ledger, and expandable scoring formula breakdown.
5. **Anomaly Analysis** — Interactive multi-method outlier overlay (`IQR`, `Z-score`, `Modified Z-score`, `Rolling`), method skips transparency, and investigation disclaimer.
6. **Historical Analytics** — Hourly/daily/monthly aggregation charts, percentile cards (`P10`–`P95`), OLS trend slope, and earlier-vs-recent half comparison.
7. **Research Workspace** — Workspace CRUD/restore, ad-hoc and workspace run execution, side-by-side Run Comparison (`Run B − Run A`), pinned CSV/PDF downloads, and AI context inspection.
8. **About & Methodology** — Transparent documentation of valid-zero accounting, quality weights, anomaly caveats, and OpenAQ non-affiliation.

*(Screenshot assets are not yet checked into the repository; you can inspect the live interface directly at [https://airscope-lab-web.onrender.com](https://airscope-lab-web.onrender.com).)*

---

## Technology Stack

| Layer | Technologies |
| :--- | :--- |
| **Backend API & Science** | Python 3.12, FastAPI, Uvicorn, Pydantic v2, `openaq` Python SDK, Pandas, NumPy, SciPy, ReportLab |
| **Persistence & Migrations** | SQLAlchemy 2.0, `psycopg` v3 (PostgreSQL), SQLite (local default), versioned idempotent migrations (`0001`–`0003`) |
| **Frontend Workbench** | React 18, TypeScript 5, Vite 6 (`React.lazy` + manual vendor chunks), Tailwind CSS, Recharts, Framer Motion, Lucide Icons |
| **Testing & Quality** | Pytest, Ruff, Vitest, Testing Library, Playwright (Chromium E2E), GitHub Actions CI |
| **Containers & Hosting** | Dockerfiles (`python:3.12-slim`, `nginx:1.27-alpine`), `docker-compose.yml`, Render Blueprint (`render.yaml`) |

---

## System Architecture

```text
+-----------------------------------+        HTTPS / CORS        +---------------------------------------+
|  Render Static Site (CDN / Vite)  | -------------------------> |  Render Python Web Service (FastAPI)  |
|  airscope-lab-web.onrender.com    |  VITE_API_BASE_URL         |  airscope-lab-api.onrender.com        |
|  (Zero secrets in browser bundle) |                            |  Uvicorn 0.0.0.0:$PORT                |
+-----------------------------------+                            +-------------------+-------------------+
                                                                                     |
                                         +-------------------------------------------+-------------------------------------------+
                                         |                                                                                       |
                                         v                                                                                       v
                         +-------------------------------+                                                       +-------------------------------+
                         |  Official OpenAQ API v3 SDK   |                                                       | PostgreSQL (or local SQLite)  |
                         |  OPENAQ_API_KEY (server-only) |                                                       | Migrations 0001-0003,         |
                         |  TTL cache + rate limiter     |                                                       | deduplicated measurements &   |
                         +-------------------------------+                                                       | pinned run manifests          |
                                                                                                                 +-------------------------------+
```

- Detailed architecture documentation: [`docs/architecture.md`](docs/architecture.md)
- API integration & rate limiting: [`docs/api-integration.md`](docs/api-integration.md)
- Database schema & migrations (`0001`–`0003`): [`docs/database-schema.md`](docs/database-schema.md)

---

## Methodology Highlights

- **OpenAQ v3 Ingestion:** Queries `/v3/locations`, `/v3/sensors`, `/v3/locations/{id}/latest`, `/v3/sensors/{id}/measurements|hours|days|years`, and `/v3/licenses` via the official `openaq` SDK. Timestamps normalize to UTC ISO-8601 alongside preserved local offsets; deduplication uses a deterministic SHA-256 `record_fingerprint`. See [`docs/api-integration.md`](docs/api-integration.md).
- **Data Quality & Anomaly Screening:** Quality scores never discard records silently; negative readings, unit drift (`mg/m³` -> `µg/m³`), zero flatlines, gaps, and missing counts remain explicitly inspectable. Anomaly flags are never treated as automated sensor diagnosis or health alerts. See [`docs/quality-scoring.md`](docs/quality-scoring.md) and [`docs/anomaly-detection.md`](docs/anomaly-detection.md).
- **Historical Analytics:** Aggregations respect either `UTC` or `Asia/Kolkata` day/month boundaries consistently for bucket grouping. See [`docs/historical-analytics.md`](docs/historical-analytics.md).
- **Reproducible Runs & Exports:** Each run persists summary snapshots (`research_runs`) plus an ordered manifest (`research_run_measurements`) pointing to exact `(measurement_id, record_fingerprint, seq_idx)` rows so CSV re-exports never silently drift after newer ingestions. Exports sanitize formula prefixes (`=`, `+`, `-`, `@`, `\t`, `\r`) against CSV injection (CWE-1236) and escape untrusted PDF text. See [`docs/research-run-history.md`](docs/research-run-history.md) and [`docs/export-methodology.md`](docs/export-methodology.md).

---

## Local Setup & Installation

### 1. Environment Configuration
Copy `.env.example` to `.env` at the repository root and set your server-side `OPENAQ_API_KEY`:

```bash
cp .env.example .env
```

### 2. Backend (FastAPI + Python)
```bash
cd backend
python -m venv .venv
# Windows PowerShell: .\.venv\Scripts\Activate.ps1
# macOS/Linux: source .venv/bin/activate
pip install -e ".[dev]"
# Include PostgreSQL driver when targeting PostgreSQL:
# pip install -e ".[dev,postgres]"
uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

### 3. Frontend (React + Vite + TypeScript)
```bash
cd frontend
npm install
# Optional build/dev API URL override (defaults to http://localhost:8000):
# VITE_API_BASE_URL=http://localhost:8000
npm run dev
```

Open `http://localhost:5173`.

### 4. Local Containers (Optional)
```bash
docker compose up --build
# With local PostgreSQL container:
docker compose --profile postgres up --build
```

---

## Environment Variables

All secrets remain strictly server-side (`backend/`). Never put secrets into `VITE_*` build variables or commit `.env` to Git (see [`.env.example`](.env.example)).

| Variable | Scope | Default / Example | Purpose |
| :--- | :--- | :--- | :--- |
| `OPENAQ_API_KEY` | Backend (Secret) | *(Required on server)* | Official OpenAQ API v3 authentication key |
| `AIRSCOPE_ENV` | Backend | `development` / `production` | Runtime environment identifier |
| `LOG_LEVEL` | Backend | `INFO` | Logging verbosity (with automatic key/header redaction) |
| `DATABASE_URL` | Backend | `sqlite:///./data/airscope.db` | SQLite path or PostgreSQL URL (`postgres://` / `postgresql://` auto-normalized to `postgresql+psycopg://`) |
| `CORS_ORIGINS` | Backend | `http://localhost:5173` | Comma-separated allowed browser origins (set to live frontend origin in production) |
| `CACHE_DIR` | Backend | `./data/cache` | Filesystem TTL cache directory |
| `CACHE_TTL_SECONDS` | Backend | `900` | Upstream OpenAQ response cache TTL |
| `OPENAQ_MAX_REQUESTS_PER_MINUTE` | Backend | `50` | Token-bucket upstream cap below OpenAQ's 60 req/min limit |
| `BACKEND_RATE_LIMIT_PER_MINUTE` | Backend | `120` | Inbound sliding-window request cap per client |
| `MAX_EXPORT_ROWS` | Backend | `50000` | Upper bound for CSV export row generation |
| `AI_ENABLED` | Backend | `false` | AI integration feature toggle (**disabled by default**) |
| `AI_PROVIDER` | Backend | `none` | Active AI backend (`none` by default) |
| `VITE_API_BASE_URL` | Frontend (Public) | `http://localhost:8000` | Build-time FastAPI base URL embedded into Vite bundle |

---

## Render Deployment Architecture

Infrastructure is declared in [`render.yaml`](render.yaml):

- **Frontend (`airscope-lab-web`):** Render **Static Site** (Free) built from `frontend/` (`npm ci && npm run build`), publishing `frontend/dist` with SPA rewrite `/* -> /index.html` and build-time `VITE_API_BASE_URL=https://airscope-lab-api.onrender.com`.
- **Backend (`airscope-lab-api`):** Render **Python Web Service** (Free) rooted at `backend/`, installing `.[postgres]`, running `uvicorn app.main:app --host 0.0.0.0 --port $PORT`, health-checked at `/api/v1/health`, with `AI_ENABLED=false` and `CORS_ORIGINS=https://airscope-lab-web.onrender.com`.
- **Database (`airscope-lab-db`):** Render **PostgreSQL** (Free, 1 GB SSD) injected into `DATABASE_URL` via `fromDatabase` and normalized by `normalize_database_url()` before running startup migrations (`0001`–`0003`).

**Deploying via Blueprint:**
1. Connect `SymbioteX01/AirScope-Lab` (`main` branch) in the Render Dashboard via **New -> Blueprint**.
2. Set `OPENAQ_API_KEY` directly in `airscope-lab-api` Environment variables.
3. Point `VITE_API_BASE_URL` in `airscope-lab-web` to the backend `onrender.com` URL and trigger a rebuild, then set `CORS_ORIGINS` on `airscope-lab-api` to the frontend `onrender.com` URL.

---

## Testing & Verification

All automated suites mock external OpenAQ calls and run without a live API key (CI workflow: [`.github/workflows/ci.yml`](.github/workflows/ci.yml)):

```bash
# Backend formatting, lint, and unit/integration tests
cd backend
ruff format --check app ../tests
ruff check app ../tests
pytest ../tests -v

# Optional live PostgreSQL compatibility suite (requires running PostgreSQL instance):
# AIRSCOPE_TEST_POSTGRES_URL="postgresql+psycopg://postgres@127.0.0.1:5432/airscope_test" pytest ../tests/integration/test_postgres_compatibility.py -v

# Frontend unit/UI tests, TypeScript + Vite production build, and Playwright Chromium E2E
cd frontend
npm test
npm run build
npm run test:e2e
```

---

## Security & API-Key Policy

- **Backend Key Isolation:** `OPENAQ_API_KEY` is read solely by `backend/app/core/config.py` (`SecretStr`), never returned in `/api/v1/health` or error payloads, and never included in Vite bundles.
- **Log & Error Redaction:** Structured logging filters and exception handlers scrub API keys, `X-API-Key`, authorization headers, and 64-character hex tokens before emitting logs or database error snapshots.
- **Input & Export Hardening:** Pydantic validation on all endpoints, `CORS_ORIGINS` allowlisting, inbound sliding-window rate limiting, CWE-1236 formula-injection sanitization in CSVs, and XML escaping in ReportLab PDFs.
- **Vulnerability Disclosure:** See [SECURITY.md](SECURITY.md) and [`docs/security.md`](docs/security.md).

---

## OpenAQ Attribution & Licensing

- **Original Code:** Licensed under the **Apache License, Version 2.0** (see [LICENSE](LICENSE) and [NOTICE](NOTICE)).
- **OpenAQ Integration:** Uses the Apache-2.0 [`openaq-python`](https://github.com/openaq/openaq-python) SDK against the [OpenAQ API v3](https://docs.openaq.org/) in compliance with the [OpenAQ Terms of Use](https://docs.openaq.org/about/terms).
- **Environmental Data Licenses:** Downstream datasets preserve provider licensing flags from `/v3/licenses` in database provenance, API responses, CSV headers, and PDF reports. See [`docs/attribution.md`](docs/attribution.md).

---

## Known Limitations & Future Improvements

- **Render Free-Tier Service Sleep:** `airscope-lab-api` sleeps after ~15 minutes without HTTP traffic, adding ~30–60 seconds on the first request after idle periods.
- **Render Free PostgreSQL 30-Day Expiration:** Free Render PostgreSQL instances expire 30 days after creation (followed by a 14-day grace period before deletion). Treat this live deployment as a public demonstration environment rather than durable long-term research storage.
- **Ephemeral Container Disk:** The Render Web Service filesystem resets on redeploys or restarts, so persisted workspaces and runs rely on `DATABASE_URL` PostgreSQL storage rather than local SQLite or local disk cache files.
- **AI Modules Inactive by Default:** Natural-language exploration and automated research summaries remain intentionally disabled (`AI_ENABLED=false`) via `DisabledAIProvider` until an explicitly audited provider adapter is configured.
- **Future Improvements:** Interactive repository screenshots, scheduled external PostgreSQL backups/managed persistent hosting, multi-station batch workspace comparisons, and opt-in provenance-grounded AI narrative synthesis.

---

## Contributing & Documentation Index

Contributions upholding scientific integrity, OpenAQ compliance, and security standards are welcome—see [CONTRIBUTING.md](CONTRIBUTING.md).

- [System Architecture](docs/architecture.md) · [API Integration](docs/api-integration.md) · [Database Schema](docs/database-schema.md)
- [Data Methodology](docs/data-methodology.md) · [Quality Scoring](docs/quality-scoring.md) · [Anomaly Detection](docs/anomaly-detection.md) · [Historical Analytics](docs/historical-analytics.md)
- [Research Workspaces](docs/research-workspaces.md) · [Run History](docs/research-run-history.md) · [Export Methodology](docs/export-methodology.md) · [AI Architecture](docs/ai-integration-architecture.md)
- [Security Controls](docs/security.md) · [Attribution & Licensing](docs/attribution.md) · [Roadmap](docs/roadmap.md)
