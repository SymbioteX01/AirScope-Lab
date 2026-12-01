# Phased Delivery Roadmap — AirScope Lab

This roadmap governs the disciplined, milestone-gated build of AirScope Lab. Each phase produces verifiable artifacts and passes validation before advancing.

---

## Phase 1 — Repository, Architecture & Governance *(Completed)*
- Inspect workspace and establish clean project layout (`backend/`, `frontend/`, `tests/`, `docs/`, `.github/workflows/`).
- Create governance and legal files (`README.md`, `LICENSE`, `NOTICE`, `CONTRIBUTING.md`, `SECURITY.md`, `.env.example`, `.gitignore`, `docker-compose.yml`).
- Author core specifications (`architecture.md`, `api-integration.md`, `data-methodology.md`, `security.md`, `attribution.md`, `roadmap.md`).
- **Gate:** Approved.

## Phase 2 — OpenAQ v3 Ingestion Engine & FastAPI Backend *(Completed)*
- Configure `backend/pyproject.toml` and core settings (`pydantic-settings`, `SecretStr`, redacting logger).
- Implement official `openaq` Python SDK client wrapper with token-bucket rate limiter, timeouts, pagination bounds, and TTL response cache.
- Implement Pydantic normalization schemas (UTC timestamps, explicit raw/normalized units, `/v3/licenses` resolution).
- Expose FastAPI endpoints for India-first discovery (Pune, Maharashtra, and wider India), sensor inspection, and bounded ingestion, plus mocked unit/integration tests.

## Phase 3 — Data Quality Auditor, Anomaly Detection & Historical Analytics *(Completed)*
- Implement SQLite/PostgreSQL persistence with idempotent versioned migrations and SHA-256 fingerprint deduplication.
- Implement missing-value vs. valid-zero accounting, temporal coverage, cadence stats, duplicate detection, invalid timestamp/value checks, gap intervals, and weighted data-quality scoring.
- Implement IQR, Z-score, Modified Z-score (MAD), and rolling-window deviation screening (labeled strictly as statistical flags requiring investigation).
- Implement hourly/daily/monthly aggregations, distribution statistics, OLS trend slopes, period-over-period comparisons, and UTC/IST display alignment.
- Expose FastAPI `/api/v1/sensors/{id}/ingest`, `/quality`, `/anomalies`, `/analytics`, and `/summary` endpoints with comprehensive offline Pytest coverage.

## Phase 4 — Scientific React Research Workbench *(Completed)*
- Scaffold Vite + React + TypeScript + Tailwind CSS + Recharts + Framer Motion frontend with dark/light themes.
- Implement typed `AirScopeApiClient` with `VITE_API_BASE_URL`, `AbortController` request cancellation, and backend error/retry handling.
- Build all 7 workbench sections: Overview, Explore Stations (Pune/Maharashtra/India presets), Sensor Workbench, Data Quality, Anomaly Analysis, Historical Analytics, and About & Methodology.
- Add Vitest + Testing Library unit/UI tests and verify production `tsc -b && vite build` alongside full backend Pytest regression.

## Phase 5 — Reproducible Workspace, Exports & AI-Ready Interfaces *(Completed & Approved)*
- Persist saved research workspaces (`research_workspaces`) and immutable research runs (`research_runs`) via SQLAlchemy 2.0 and schema migration `0002`.
- Implement deterministic run execution, run comparison, sanitized CSV exports (CWE-1236 protected), and multi-page ReportLab PDF research reports with embedded vector trend plots.
- Define typed `backend/app/ai/` interfaces (`ResearchContext`, `StructuredAnalysisRepresentation`, `AIResearchProvider`, `DisabledAIProvider`, disabled by default).
- Integrate `ResearchWorkspaceView` and export workflows into the React workbench with comprehensive backend & frontend test suites.

## Phase 6 — End-to-End Testing, Optimization, Security Hardening & Release Preparation *(Completed — Awaiting Final Review)*
- Implement pinned `research_run_measurements` manifest (migration `0003`) so run measurement CSV exports never drift after later ingestions or silently substitute missing rows.
- Add real-browser Chromium Playwright E2E suite (`frontend/e2e/airscope.spec.ts`) covering full research workflows, verified CSV & PDF downloads, theme/timezone toggles, responsive mobile/tablet drawers, and offline error recovery.
- Verify real PostgreSQL compatibility (`psycopg[binary]`, migrations `0001`–`0003`, constraints, deduplication, rollback) alongside SQLite.
- Optimize frontend bundle with `React.lazy` route splitting and Vite `manualChunks` vendor separation.
- Finalize `backend/Dockerfile`, `frontend/Dockerfile`, `docker-compose.yml`, GitHub Actions CI (`.github/workflows/ci.yml`), and release documentation (without pushing or publishing).
