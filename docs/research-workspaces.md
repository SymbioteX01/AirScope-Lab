# Reproducible Research Workspaces — AirScope Lab

**Modules:** `backend/app/workspace/` (`schemas.py`, `repository.py`, `service.py`)

---

## 1. Purpose

AirScope Lab separates **ephemeral exploration** from **saved reproducible analysis configurations** (`ResearchWorkspaceModel`). A saved workspace captures every analytical parameter needed to re-run or audit an environmental study without storing credentials or duplicating raw time-series tables.

---

## 2. Captured Configuration Fields

- **Identity & Notes:** `name`, `description`, `notes`
- **Target Scope:** `location_id`, `location_name`, `sensor_id`, `parameter_name`, `parameter_display_name`, `units`
- **Temporal Window & Alignment:** `data_granularity` (`measurements` | `hours` | `days` | `years`), `datetime_from_utc`/`datetime_to_utc` (for sub-daily) or `date_from`/`date_to` (for daily/yearly), `display_timezone` (`UTC` | `Asia/Kolkata`)
- **Acquisition Mode:** `source_mode` (`auto` | `stored` | `live`)
- **Analytical Parameters:** `quality_config`, `anomaly_config`, `analytics_config`
- **Audit Timestamps:** `created_at_utc`, `updated_at_utc`

---

## 3. Lifecycle & Safety Rules

- **CRUD Endpoints:** `POST /api/v1/workspaces`, `GET /api/v1/workspaces`, `GET /api/v1/workspaces/{id}`, `PATCH /api/v1/workspaces/{id}`, `DELETE /api/v1/workspaces/{id}`.
- **Window Validation:** Enforces OpenAQ v3 rules separating sub-daily (`datetime_*`) and daily/yearly (`date_*`) bounds.
- **Non-Destructive Deletion:** Deleting a workspace sets `workspace_id = NULL` on associated `research_runs` (`ON DELETE SET NULL`), preserving `workspace_name_snapshot` and all historical run outputs.
- **Zero Secrets:** Workspaces never persist `OPENAQ_API_KEY` or `AI_API_KEY`.
