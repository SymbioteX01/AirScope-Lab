# Data Quality Scoring Methodology — AirScope Lab

**Module:** `backend/app/quality/` (`schemas.py`, `auditor.py`)

---

## 1. Design Principles

1. **Zero-vs-Missing Separation:** Valid `0.0` readings (`is_zero=True, is_missing=False`) count toward observed valid records and **never** inflate missingness. Sustained zero runs (`>= flatline_zero_run_threshold`, default `6`) emit a separate informational/warning diagnostic (`prolonged_zero_flatline`) without discarding or altering those readings.
2. **Non-Destructive Auditing:** Negative concentrations, extreme values, duplicates, and invalid timestamps are counted and surfaced with sample timestamps—never silently deleted before reporting.
3. **Operational Heuristics, Not Regulatory Grades:** Sub-score weights and operational ceilings (e.g., `pm25 > 2000 µg/m³`) are configurable engineering heuristics designed for dataset triage, **not** regulatory compliance standards (such as CPCB data-sufficiency rules).

---

## 2. Sub-Score Formulas (Each 0–100)

Given $N_{\text{total}}$ received records, $N_{\text{valid}}$ unique valid-timestamp finite observations, $N_{\text{expected}}$ expected time buckets across $[t_{\text{start}}, t_{\text{end}}]$ with cadence $\Delta t_{\text{expected}}$, $N_{\text{dup}} = N_{\text{dup\_exact}} + N_{\text{dup\_conflicting}}$, and $N_{\text{invalid}} = N_{\text{invalid\_ts}} + N_{\text{negative}} + N_{\text{extreme}}$:

1. **Completeness (`weight = 0.35`):**
   $$\text{Completeness} = 100 - \text{Missing \%}, \quad \text{Missing \%} = \min\left(100, \frac{N_{\text{missing\_buckets}}}{N_{\text{expected}}} \times 100\right)$$
   If $\Delta t_{\text{expected}}$ is configured, it is used directly; otherwise $\Delta t_{\text{expected}}$ is inferred as the median positive inter-arrival delta across valid timestamps.

2. **Temporal Regularity (`weight = 0.20`):**
   A gap occurs whenever consecutive valid observations satisfy $\Delta t_i > k \cdot \Delta t_{\text{expected}}$ (default $k = 1.5$). Let $G_{\text{missing}}$ be the sum of estimated skipped intervals across all detected gaps:
   $$\text{Regularity} = 100 \times \left(1 - \min\left(1, \frac{G_{\text{missing}}}{N_{\text{expected}}}\right)\right)$$

3. **Uniqueness (`weight = 0.15`):**
   $$\text{Uniqueness} = 100 \times \left(1 - \min\left(1, \frac{N_{\text{dup}}}{N_{\text{total}}}\right)\right)$$
   Exact duplicates (identical timestamp + identical value) and conflicting duplicates (identical timestamp + differing values) are tracked separately.

4. **Validity (`weight = 0.20`):**
   $$\text{Validity} = 100 \times \left(1 - \min\left(1, \frac{N_{\text{invalid}}}{N_{\text{total}}}\right)\right)$$
   Note: negative values are allowed for meteorological temperature parameters (`temperature`, `temp`, `dew_point`, `atemp`) and flagged for non-negative pollutant concentrations unless `allow_negative_values=True`.

5. **Consistency & Freshness (`weight = 0.10`):**
   Starts at `100.0`, subtracts unit-inconsistency penalty (`min(60, (inconsistent_unit_count / N_total) * 100)`, or at least `25.0` if `"unknown"` unit appears), and subtracts `30.0` if `freshness_seconds > stale_after_hours * 3600` (default `24.0h`).

---

## 3. Overall Score & Grade Mapping

$$\text{Overall Score} = \sum_{j=1}^{5} w_j \cdot S_j$$

If $N_{\text{valid}} = 0$, `overall_score = 0.0` and `quality_grade = "insufficient_data"`. Otherwise:
- `>= 90.0`: `excellent`
- `75.0 – 89.99`: `good`
- `50.0 – 74.99`: `fair`
- `< 50.0`: `poor`

---

## 4. Known Limitations & Assumptions

- **Single-point series:** When fewer than 2 unique valid timestamps exist and `expected_interval_seconds` is omitted, cadence cannot be inferred (`interval_source="unavailable"`), so gap detection cannot detect omitted intervals between points.
- **Operational ceilings:** Default `plausible_upper_bounds` (`pm25: 2000`, `pm10: 5000`, etc.) are screening bounds, not physical impossibility proofs. Extreme pollution plumes must still be investigated rather than discarded.
- **Weights:** Default weights (`0.35 / 0.20 / 0.15 / 0.20 / 0.10`) reflect a completeness-first research prioritization and can be customized via `QualityConfig.weights`.
