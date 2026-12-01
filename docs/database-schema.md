# Database Schema & Persistence — AirScope Lab

**Modules:** `backend/app/core/database.py`, `backend/app/core/migrations.py`, `backend/app/ingestion/repository.py`

---

## 1. Engine Support & Portability

- **Local Development Default:** SQLite (`DATABASE_URL=sqlite:///./data/airscope.db`), with automatic parent directory creation and `PRAGMA foreign_keys=ON`.
- **Optional Production Mode:** PostgreSQL via SQLAlchemy 2.0 connection string (`postgresql+psycopg://...` or `docker-compose --profile postgres up`) without changing repository or ORM code.

---

## 2. Schema Tables & Constraints

### `schema_migrations`
Tracks applied idempotent schema versions (`version` PK, `name`, `applied_at_utc`).

### `locations`
Stores normalized OpenAQ monitoring station metadata (`id` PK, `name`, `locality`, `timezone`, `country_code` indexed, `country_name`, `owner_name`, `provider_name`, `is_mobile`, `is_monitor`, `latitude`, `longitude`, `license_ids_json`, `datetime_first_utc`, `datetime_last_utc`, `updated_at_utc`).

### `sensors`
Stores pollutant instrument channels (`id` PK, `location_id` FK -> `locations.id` `ON DELETE SET NULL` indexed, `name`, `parameter_id`, `parameter_name` indexed, `parameter_display_name`, `units`, `datetime_first_utc`, `datetime_last_utc`, `updated_at_utc`).

### `ingestion_runs`
Provenance ledger for every ingested batch (`id` UUID PK, `sensor_id` indexed, `data_granularity`, `endpoint`, `query_params_json`, `retrieved_at_utc` indexed, `sdk_version`, `cache_hit`, `records_received`, `records_inserted`, `records_deduplicated`, `licenses_json`, `non_affiliation_notice`).

### `measurements`
Stores normalized measurements (`id` autoincrement PK, `sensor_id`, `ingestion_run_id` FK -> `ingestion_runs.id` `ON DELETE CASCADE`, `data_granularity`, `period_label`, `interval_str`, `datetime_from_utc`, `datetime_to_utc`, `datetime_from_local`, `datetime_to_local`, `parameter_id`, `parameter_name`, `parameter_display_name`, `raw_value`, `raw_unit`, `normalized_value`, `normalized_unit`, `unit_conversion_note`, `is_missing`, `is_zero`, `quality_flags_json`, `record_fingerprint`).

**Indexes & Deduplication Constraints:**
- `UNIQUE (sensor_id, record_fingerprint)` (`uq_measurements_sensor_fp`): prevents duplicate rows across repeated or overlapping ingestions using a deterministic SHA-256 fingerprint of `(sensor_id, granularity, period_label, interval, datetime_from_utc, datetime_to_utc, datetime_from_local, parameter_name, raw_value, raw_unit, is_missing)`.
- `ix_measurements_sensor_dt_from (sensor_id, datetime_from_utc)` for fast chronological window queries.
- `ix_measurements_sensor_granularity (sensor_id, data_granularity)` for separating `measurements`, `hours`, `days`, and `years`.

### `research_workspaces`
Persists saved workbench configurations (`id` UUID PK, station/sensor identity, granularity, date window, display timezone, source mode, quality/anomaly/analytics config JSON, `notes`, timestamps).

### `research_runs`
Stores immutable point-in-time execution snapshots (`id` UUID PK, `workspace_id` FK -> `research_workspaces.id` `ON DELETE SET NULL`, `ingestion_run_id`, status, redacted error messages, quality/anomaly/analytics config & result JSON, provenance/licenses JSON, `executed_at_utc`).

### `research_run_measurements`
Migration `0003` (`add_research_run_measurement_manifest`): lightweight immutable manifest pinning each `research_run_id` (FK -> `research_runs.id` `ON DELETE CASCADE`) to the exact ordered list of `(measurement_id, record_fingerprint, seq_idx)` records evaluated during that run without duplicating raw `measurements` rows.

---

## 3. Migration Execution

`run_migrations(engine)` runs automatically at FastAPI startup in `create_app()` and can also be invoked programmatically in tests or CLI checks. Migrations `0001`–`0003` are idempotent across SQLite and PostgreSQL.
