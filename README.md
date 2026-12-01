# AirScope Lab

**An independent, open-source environmental data-quality, statistical auditing, and reproducible research workbench.**

- **Owner:** SymbioteX01
- **Primary Data Source:** Official [OpenAQ API v3](https://docs.openaq.org/) via the official [`openaq` Python SDK](https://github.com/openaq/openaq-python)
- **Initial Research Focus:** India (Pune, Maharashtra, and comparable Indian monitoring networks where permitted data is available)
- **Status:** Phase 5 — Reproducible Research Workspace, Exports & AI-Ready Interfaces Complete *(Phases 6–7 upcoming)*

> **Independence & Attribution Notice:** AirScope Lab is an independent complementary research tool created by SymbioteX01. It is **not** affiliated with, sponsored by, or endorsed by OpenAQ, nor does it replicate OpenAQ Explorer. All retrieved datasets remain subject to their original provider licenses and attribution requirements under the [OpenAQ Terms of Use](https://docs.openaq.org/about/terms).

---

## Why AirScope Lab?

Environmental datasets often contain silent gaps, irregular sampling intervals, duplicate timestamps, unit inconsistencies, and unverified sensor spikes. AirScope Lab is designed for researchers, data engineers, and analysts who need to **audit data integrity before drawing conclusions**—not another map viewer.

### Core Capabilities

1. **Data Ingestion Engine (`backend/app/ingestion`)**
   - Integrates OpenAQ API v3 exclusively through the official `openaq` Python SDK.
   - Supports bounded queries, pagination, response caching, strict timeouts, and rate-limit awareness (`x_ratelimit_*` headers, HTTP `429` backoff).
   - Captures source attribution, retrieval timestamps, and OpenAQ `/v3/licenses` metadata (`attributionRequired`, `commercialUseAllowed`, `modificationAllowed`, `redistributionAllowed`).

2. **Data Quality Auditor (`backend/app/quality`)**
   - Computes missing-value percentages, temporal coverage, expected vs. observed measurement frequency, duplicate records, invalid timestamps, out-of-range / unexpected values, contiguous time-series gaps, and sensor-level completeness.
   - Explicitly separates **missing observations (`NaN` / absent intervals)** from **valid `0.0` measurements**.

3. **Anomaly Detection (`backend/app/anomalies`)**
   - Implements Interquartile Range (IQR), Z-score, rolling statistical deviation, and optional Isolation Forest screening.
   - Labels anomalies strictly as **statistical flags requiring scientific investigation**—never automatically discarding extreme pollution events as sensor faults.

4. **Historical Analytics (`backend/app/analytics`)**
   - Daily, weekly, and monthly trend aggregations, distribution diagnostics, cross-pollutant comparisons, and sensor coverage timelines.

5. **Reproducible Research Workspace (`backend/app/workspace`, `backend/app/reporting`)**
   - Saves analysis configurations (location, sensors, date range, quality thresholds, anomaly parameters) for deterministic re-runs.
   - Exports normalized CSV datasets and structured PDF research reports containing source attribution, license terms, retrieval timestamps, and methodological notes.

6. **AI-Ready Interfaces (`backend/app/ai`)**
   - Clean typed interfaces prepared for future natural-language querying, automated narrative summaries, anomaly investigation briefs, and held-out forecasting experiments—without fabricated outputs or unvalidated predictive claims.

---

## India-First Research Principles

- Initial workflows center on **Pune** and **Maharashtra**, expanding to additional Indian cities based on verified station availability.
- OpenAQ coverage varies across stations, parameters, and time periods. AirScope Lab surfaces actual station availability and data freshness transparently.
- Missing measurements are **never** interpolated silently or manufactured, and official CPCB AQI values are **never** fabricated or approximated as official scores.

---

## Visual & UX Direction

A high-precision scientific dark interface engineered for prolonged analytical work:
- Dark charcoal canvas (`#111317`) and deep black analytical panels (`#0A0C0F`)
- Atmospheric cyan (`#22D3EE`) and environmental green (`#34D399`) semantic accents
- High-contrast white typography, tabular numeric alignment, subtle structural grids, Recharts visualizations, and Framer Motion transitions

---

## Repository Layout

```text
airscope-lab/
├── README.md
├── LICENSE                  # Apache License 2.0 (original AirScope Lab code)
├── NOTICE                   # Copyright, non-affiliation, and third-party notices
├── CONTRIBUTING.md
├── SECURITY.md
├── .env.example             # Safe environment variable placeholders
├── .gitignore
├── docker-compose.yml       # Cost-conscious local container orchestration
├── docs/
│   ├── architecture.md      # System topology, layers, and data flow
│   ├── api-integration.md   # OpenAQ v3 & SDK integration, caching, rate limits
│   ├── data-methodology.md  # Quality metrics, anomaly semantics, India-first rules
│   ├── security.md          # Key isolation, validation, rate limiting, logging
│   ├── attribution.md       # OpenAQ terms, SDK & dataset license compliance
│   └── roadmap.md           # Phased implementation plan (Phases 1–7)
├── backend/                 # FastAPI + Python scientific backend
├── frontend/                # React + TypeScript + Vite + Tailwind workbench UI
├── tests/                   # Unit, integration (mocked OpenAQ), and E2E tests
└── .github/workflows/       # CI pipelines
```

---

## Local Development Setup

### 1. Environment Configuration
Copy `.env.example` to `.env` at the repository root and set your **server-side** `OPENAQ_API_KEY` (never expose it to `VITE_*` variables):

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
# Optional PostgreSQL driver support:
# pip install -e ".[dev,postgres]"
uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

### 3. Frontend (React + Vite + TypeScript)
```bash
cd frontend
npm install
# Optional override (defaults to http://localhost:8000):
# set VITE_API_BASE_URL=http://localhost:8000
npm run dev
```

Open `http://localhost:5173` in your browser.

### 4. Automated Test Suites (No Live API Key Required)
```bash
# Backend formatting, linting, and unit/integration tests
cd backend
ruff format --check app ../tests
ruff check app ../tests
pytest ../tests -v

# Frontend unit/UI tests, typecheck, and real-browser Playwright E2E
cd frontend
npm test
npm run build
npm run test:e2e
```

### 5. Local Containers (Optional)
```bash
docker compose up --build
# Or with optional local PostgreSQL container:
docker compose --profile postgres up --build
```

---

## Documentation Index

- [System Architecture](docs/architecture.md)
- [OpenAQ API v3 Integration](docs/api-integration.md)
- [Data Quality & Statistical Methodology](docs/data-methodology.md)
- [Quality Scoring Methodology](docs/quality-scoring.md)
- [Anomaly Detection Methodology](docs/anomaly-detection.md)
- [Historical Analytics Methodology](docs/historical-analytics.md)
- [Database Schema & Persistence](docs/database-schema.md)
- [Reproducible Research Workspaces](docs/research-workspaces.md)
- [Research Run History](docs/research-run-history.md)
- [Export Methodology (CSV & PDF)](docs/export-methodology.md)
- [AI-Ready Research Architecture](docs/ai-integration-architecture.md)
- [Security Architecture & Controls](docs/security.md)
- [Attribution & Licensing Compliance](docs/attribution.md)
- [Phased Delivery Roadmap](docs/roadmap.md)

---

## Security & API Key Policy

`OPENAQ_API_KEY` is strictly server-side. It must **never** be embedded in React/Vite client bundles, committed to Git, logged, or bypassed using multiple accounts. See [SECURITY.md](SECURITY.md) and [docs/security.md](docs/security.md).

---

## License

Original source code in AirScope Lab is licensed under the **Apache License, Version 2.0**. See [LICENSE](LICENSE) and [NOTICE](NOTICE). Third-party libraries and ingested environmental datasets remain under their respective licenses.
