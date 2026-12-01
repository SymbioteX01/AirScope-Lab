# Research Run History & Reproducibility — AirScope Lab

**Modules:** `backend/app/workspace/service.py`, `backend/app/api/routes/runs.py`

---

## 1. Immutable Run Snapshots

Each execution (`POST /api/v1/workspaces/{id}/run` or `POST /api/v1/runs/execute`) creates an immutable `ResearchRunModel` row recording:
- `id` (UUID), `workspace_id`, `workspace_name_snapshot`, `executed_at_utc`
- Station/sensor identity, granularity, window, `display_timezone`, `source_mode`, `data_source_used` (`stored` | `live`)
- `ingestion_run_id` reference (linking to `ingestion_runs` without duplicating raw `measurements` rows!)
- `status` (`success` | `partial_success` | `failed`) and `error_message` (for unavailable/deleted sensors or partial module errors)
- Exact configuration and result snapshots (`quality_*`, `anomaly_*`, `analytics_*`), `provenance`, and `/v3/licenses` metadata.

---

## 2. Reproducibility & Pinned Measurement Manifest

- **Why Snapshots Matter:** Because upstream OpenAQ feeds can receive late-arriving corrections or new records, `research_runs` persists analytical result snapshots and pins evaluated raw records so past findings and exports do not silently drift when new data is ingested.
- **Storage Efficiency Without Row Duplication:** Raw measurements remain deduplicated in `measurements` via `(sensor_id, record_fingerprint)`. Instead of cloning raw measurement rows per run, migration `0003` stores ordered `(measurement_id, record_fingerprint, seq_idx)` references in `research_run_measurements`.
- **Immutable CSV Re-Export & Integrity Reporting:** `GET /api/v1/runs/{run_id}/export/csv?dataset=measurements` resolves exclusively from the run's pinned manifest (ordered by `seq_idx`, verified by `record_fingerprint`) and emits an `X-AirScope-Snapshot-Integrity` header plus `# snapshot_integrity=...` metadata comment (`complete`, `partial_missing`, or `404` `snapshot_unavailable` if all pinned rows were manually purged—never silently substituting newer or unrelated rows).
- **Run Comparison (`GET /api/v1/runs/compare`):** Computes exact diffs across `configuration_differences` and numeric `delta = run_b - run_a` across `metric_differences`.
