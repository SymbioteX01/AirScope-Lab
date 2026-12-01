# Export Methodology (CSV & PDF) — AirScope Lab

**Modules:** `backend/app/reporting/csv_exporter.py`, `backend/app/reporting/pdf_reporter.py`

---

## 1. CSV Exports

Supported via `GET /api/v1/runs/{run_id}/export/csv?dataset=...` (`measurements`, `quality`, `anomalies`, `analytics`, `run_metadata`) and `GET /api/v1/sensors/{sensor_id}/export/csv?dataset=...`:
- **Timestamps & Units:** All primary timestamps are UTC ISO-8601 (`datetime_from_utc`, `timestamp_utc`, `bucket_start_utc`); raw and normalized values/units are preserved side by side.
- **Zero vs. Missing:** Valid `0.0` readings export as `0.0` with `is_zero=true, is_missing=false`. Missing readings export as empty numeric cells (`""`) with `is_missing=true`.
- **Provenance & Snapshot Header:** Metadata `#` comment lines record `generated_at_utc`, `sensor_id`, `research_run_id`, `snapshot_integrity` (when exporting a pinned run measurement snapshot), `source_platform`, resolved `licenses`, OpenAQ attribution, and the non-affiliation disclaimer. Run measurement CSV responses also include the `X-AirScope-Snapshot-Integrity` HTTP header (`complete`, `partial_missing`, or `legacy_unpinned`).
- **Security Controls:**
  - **CSV Formula Injection (CWE-1236):** `sanitize_csv_text()` prefixes any string starting with `=`, `+`, `-`, `@`, `\t`, or `\r` with `'`, and strips embedded newlines.
  - **Path Traversal & Row Caps:** `sanitize_filename()` enforces single-segment safe filenames, and exports exceeding `MAX_EXPORT_ROWS` (default `50,000`) fail explicitly with `422`.

---

## 2. PDF Research Reports

Supported via `GET /api/v1/runs/{run_id}/export/pdf` using pure-Python `reportlab`:
- **Sections Included:** Title/Run ID, generation timestamp (UTC), station/sensor/window/provenance table, Data Quality score & 5-dimension table & issues, Statistical Anomaly screening disclaimer & method/flag tables, Historical Analytics summary + embedded vector `LinePlot` (when `>= 2` non-empty buckets exist), methodological limitations, and OpenAQ attribution & license table.
- **Text Escaping:** All untrusted strings pass through `xml.sax.saxutils.escape()` before PDF paragraph rendering.
- **Graceful Degradation:** Partial or failed runs still render valid multi-page PDFs noting unavailable sections without fabricating numbers or charts.
