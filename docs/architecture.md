# System Architecture — AirScope Lab

## 1. Architectural Vision

AirScope Lab is structured as a modular, layered research workbench rather than a thin web proxy or map viewer. Every analytical operation separates **data acquisition**, **normalization & provenance**, **data-quality auditing**, **statistical anomaly screening**, **historical aggregation**, and **reproducible export**.

```text
+-------------------------------------------------------------------+
|                     React + TypeScript Workbench                  |
|   Vite | Tailwind CSS | Recharts | Framer Motion | No API Keys    |
+---------------------------------+---------------------------------+
                                  | HTTPS / JSON (Pydantic-validated)
+---------------------------------v---------------------------------+
|                        FastAPI Application                        |
|   API Routers | Input Schemas | Rate Limiter | Error Sanitizer    |
+-------+----------------+----------------+----------------+--------+
        |                |                |                |
+-------v------+ +-------v------+ +-------v------+ +-------v------+
| Ingestion    | | Quality      | | Anomaly      | | Historical   |
| Engine       | | Auditor      | | Screening    | | Analytics    |
| (openaq SDK) | | (Pandas/NP)  | | (SciPy/SkL)  | | (Trends/Dist)|
+-------+------+ +-------+------+ +-------+------+ +-------+------+
        |                |                |                |
        +----------------+-------+--------+----------------+
                                 |
+--------------------------------v----------------------------------+
|            Workspace, Reproducibility & Reporting Layer           |
|  Saved Configs | Provenance Ledger | CSV Exporter | PDF Reports   |
|  AI-Ready Interfaces (Protocols only; no fabricated outputs)      |
+--------------------------------+----------------------------------+
                                 |
+--------------------------------v----------------------------------+
|                  Persistence & Caching Layer                      |
|  SQLite (local dev) / PostgreSQL (prod) | TTL Disk/API Cache      |
+-------------------------------------------------------------------+
                                 |
                      Server-Side X-API-Key
                                 |
+--------------------------------v----------------------------------+
|                Official OpenAQ API v3 (openaq SDK)                |
+-------------------------------------------------------------------+
```

---

## 2. Frontend Workbench Architecture (`frontend/src/`)

- **Build & Tooling:** Vite 6 + React 18 + TypeScript + Tailwind CSS + Recharts + Framer Motion + Vitest.
- **Configuration:** `VITE_API_BASE_URL` (defaults to `http://localhost:8000`). **Zero** OpenAQ API keys or upstream OpenAQ calls exist in the browser.
- **API Client (`src/api/client.ts`, `src/api/types.ts`):** Typed `AirScopeApiClient` mirroring backend Pydantic schemas, supporting `AbortSignal` cancellation for station/sensor switches, structured `ErrorEnvelope` parsing, and unreachable-backend retry handling.
- **State Context (`src/context/WorkbenchContext.tsx`):** Coordinates selected station/sensor, data-window bounds, `UTC`/`Asia/Kolkata` timezone toggle, `auto`/`stored`/`live` source mode, health polling, and dark/light theme persistence.
- **Primary Views (`src/views/`):** `OverviewView`, `ExploreStationsView`, `SensorWorkbenchView`, `DataQualityView`, `AnomalyAnalysisView`, `HistoricalAnalyticsView`, `ResearchWorkspaceView`, and `AboutMethodologyView`.

---

## 3. Backend Module Boundaries (`backend/app/`)

| Package | Responsibility | Key Dependencies |
| :--- | :--- | :--- |
| `core/` | Settings (`pydantic-settings`), structured logging with secret redaction, exceptions, rate limiters, SQLite/PostgreSQL engine & versioned schema migrations | `pydantic-settings`, `sqlalchemy` |
| `ingestion/` | Official `openaq` SDK adapter, pagination, token-bucket rate limiter, response cache, unit/timestamp normalization, license capture, deduplicating measurement repository | `openaq`, `pydantic`, `pandas`, `sqlalchemy` |
| `quality/` | Missingness accounting, valid-zero preservation, temporal coverage, frequency estimation, duplicate detection, invalid timestamp/value checks, gap intervals, weighted scoring | `numpy`, `pydantic` |
| `anomalies/` | Explainable statistical screening: IQR, Z-score, Modified Z-score (MAD), and rolling-window deviation; always emits statistical flags requiring investigation | `numpy`, `pandas`, `pydantic` |
| `analytics/` | Hourly, daily, and monthly aggregations, distribution quantiles, OLS trend slope, period-over-period comparisons, UTC/IST alignment | `numpy`, `scipy`, `pydantic` |
| `workspace/` | Persisted `ResearchWorkspaceModel` configs, immutable `ResearchRunModel` snapshots, run execution & run comparison | `sqlalchemy`, `pydantic` |
| `reporting/` | Sanitized CSV exports (CWE-1236 protected) and ReportLab PDF research reports with vector trend plots & attribution | `reportlab`, `pydantic` |
| `ai/` | Credential-free `ResearchContext`, `StructuredAnalysisRepresentation`, `AIResearchProvider`, and `DisabledAIProvider` (disabled by default) | `pydantic` |
| `api/` | FastAPI v1 routers (`health`, `locations`, `sensors`, `analysis`, `workspaces`, `runs`, `licenses`), dependency injection, inbound rate limiting | `fastapi` |

---

## 3. Data Flow & Provenance Lifecycle

1. **Discovery (India-First):** User queries locations (defaulting to India / Pune / Maharashtra filters) via `GET /api/v1/locations`. The backend checks the local TTL cache first, then calls `openaq` SDK `locations.list(...)` and resolves associated license IDs.
2. **Sensor Inspection:** For a selected location, the backend retrieves sensor metadata (`locations.sensors(...)` / `sensors.get(...)`) showing exact parameter, unit, first/last seen timestamps, and actual station freshness.
3. **Bounded Ingestion:** User selects sensor(s), granularity (`measurements`, `hours`, `days`), and date bounds (`date_from`, `date_to`). The ingestion engine paginates safely, validates each record via Pydantic, normalizes timestamps to UTC ISO-8601 (while preserving local timezone display context), and records `retrieved_at_utc` + source license metadata.
4. **Quality Audit First:** Before plotting trends or detecting anomalies, the Quality Auditor builds a canonical completeness report distinguishing valid `0.0` measurements from missing intervals.
5. **Statistical Screening & Analytics:** Anomaly detectors and historical aggregators operate on the audited series without mutating or fabricating missing points.
6. **Reproducibility & Export:** The researcher saves the analysis configuration (`AnalysisConfig`) and exports a normalized CSV or PDF research report containing full provenance, OpenAQ attribution, provider license flags, and methodological caveats.

---

## 4. Storage Strategy (Cost-Conscious & Portable)

- **Default Local Mode:** SQLite (`DATABASE_URL=sqlite:///./data/airscope.db`) + filesystem TTL cache (`./data/cache`) so contributors and researchers can run the entire workbench with zero external cloud databases.
- **Production / Multi-User Mode:** PostgreSQL via SQLAlchemy URI swap (`docker-compose --profile postgres up`), without changing domain logic.
- **What Is Persisted:** Ingested normalized measurements (deduplicated via deterministic SHA-256 `record_fingerprint`), location/sensor metadata, ingestion provenance runs, versioned `schema_migrations`, and bounded TTL API caches—avoiding unnecessary bulk mirroring of the entire OpenAQ archive. See [database-schema.md](database-schema.md).
