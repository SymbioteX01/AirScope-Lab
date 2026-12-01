# Data Quality & Statistical Methodology — AirScope Lab

## 1. Guiding Scientific Principle

Environmental monitoring data is observational, messy, and uneven. AirScope Lab treats **data-quality auditing as a mandatory precursor** to interpretation. No measurement is silently fabricated, smoothed over, or assumed complete.

---

## 2. Missing Data vs. Valid Zero Measurements

A core failure mode in naive analytics pipelines is conflating absent readings with `0.0`:
- **Valid Zero (`0.0`):** An explicit sensor observation recorded at timestamp $t$ with numeric value `0.0` (e.g., near-zero CO or O₃ reading within instrument baseline). It **counts toward observed records** and **does not** increment missingness, though sustained flatline zeros are tracked separately as a potential sensor-freeze diagnostic.
- **Missing Observation (`NaN` / Absent Interval):** Either an expected timestamp bucket with no observation or a record whose value is `None`/`NaN`. It **increments missingness** and **reduces temporal coverage**.

---

## 3. Data Quality Auditor Metrics (`backend/app/quality/`)

Given a sensor time series over requested window $[t_{\text{start}}, t_{\text{end}}]$ and expected cadence $\Delta t$ (inferred from median positive inter-arrival interval or explicitly specified, e.g., `1h` or `1d`):

1. **Expected vs. Observed Records:**
   - $N_{\text{expected}} = \lfloor (t_{\text{end}} - t_{\text{start}}) / \Delta t \rfloor + 1$ (on aligned bucket grid).
   - $N_{\text{observed\_valid}}$ = unique timestamps with finite numeric values.
2. **Missing-Value Percentage:**
   - $\text{Missing \%} = \left(1 - \frac{N_{\text{observed\_valid}}}{N_{\text{expected}}}\right) \times 100$, bounded to $[0, 100]$.
3. **Temporal Coverage:**
   - Fraction of expected time buckets containing at least one valid measurement, plus actual observed span $[t_{\text{first}}, t_{\text{last}}]$ vs. requested span.
4. **Measurement Frequency:**
   - Empirical distribution of inter-arrival intervals ($\Delta t_i = t_i - t_{i-1}$): median, p10, p90, and modal cadence.
5. **Duplicate Records:**
   - Exact duplicates (identical UTC timestamp + identical value) and conflicting duplicates (identical UTC timestamp + differing values), reported with counts and sample timestamps.
6. **Invalid Timestamps:**
   - Unparseable timestamps, future-dated timestamps beyond retrieval time + clock-skew tolerance, or timestamps outside requested bounds.
7. **Unexpected Measurement Values:**
   - Negative concentrations (for strictly non-negative physical quantities like $\text{PM}_{2.5}$, $\text{PM}_{10}$, $\text{NO}_2$, $\text{SO}_2$, $\text{O}_3$, $\text{CO}$), non-finite values (`NaN`, `Inf`), or values exceeding physically plausible sensor ceilings—flagged with reason codes without deleting raw data.
8. **Time-Series Gaps:**
   - Contiguous intervals where $\Delta t_i > k \cdot \Delta t_{\text{expected}}$ (default $k = 1.5$), ranked by duration so researchers see outage windows immediately.
9. **Sensor-Level Completeness Grade:**
   - Transparent numeric completeness score (0–100%) alongside per-sensor freshness (`time_since_last_observation`).

---

## 4. Anomaly Detection Semantics (`backend/app/anomalies/`)

AirScope Lab implements four explainable statistical screening methods (`iqr`, `zscore`, `modified_zscore`, and `rolling`). **Every detection is labeled strictly as `statistical_flag_requires_investigation`—never automatically classified as a sensor malfunction, and never interpreted as a medical or health-risk conclusion.** High pollution episodes (e.g., winter inversions, crop-residue burning, festival emissions, traffic surges) produce genuine extreme values that must not be discarded blindly.

1. **Interquartile Range (IQR) Screening (`iqr`):**
   - Computes $Q_1$, $Q_3$, and $\text{IQR} = Q_3 - Q_1$.
   - Flags values outside $[Q_1 - c \cdot \text{IQR},\ Q_3 + c \cdot \text{IQR}]$ (configurable `iqr_multiplier`, default $c = 1.5$).
2. **Global Z-Score (`zscore`):**
   - Classical $z_i = (x_i - \mu) / \sigma$ with configurable `zscore_threshold` (default `3.0`).
3. **Modified Z-Score (`modified_zscore`):**
   - Iglewicz-Hoaglin MAD score $M_i = 0.6745 (x_i - \tilde{x}) / \text{MAD}$ (default `modified_zscore_threshold = 3.5`), robust to skewed air-quality distributions.
4. **Rolling-Window Deviation (`rolling`):**
   - Centered sliding window (default `rolling_window = 24`) computing local mean and local SD to detect transient spikes relative to diurnal/local baselines.

See detailed formulas, safe constant/sparse guards, and limitations in [quality-scoring.md](quality-scoring.md), [anomaly-detection.md](anomaly-detection.md), and [historical-analytics.md](historical-analytics.md).

---

## 5. India-First Research Rules

- **Primary Focus:** Default presets highlight **Pune** and **Maharashtra**, with extensible discovery across Indian cities where OpenAQ v3 reports active or historical stations.
- **Coverage Transparency:** OpenAQ aggregates selected feeds and does not guarantee complete national monitoring coverage. AirScope Lab explicitly displays station count, parameter gaps, and last-updated timestamps.
- **No Fabricated CPCB AQI:** Official Indian National Air Quality Index (CPCB AQI) depends on specific 24-hour/8-hour averaging rules, minimum 16-hour data sufficiency, and at least three pollutants including $\text{PM}_{2.5}$ or $\text{PM}_{10}$. AirScope Lab **never** invents or labels partial OpenAQ statistics as official CPCB AQI values.

---

## 6. Reproducibility, Exports & AI Boundaries

- **Immutable Run Snapshots:** Reproducible research runs snapshot configuration, `ingestion_run_id`, statistical outputs, and OpenAQ provenance/license metadata. See [research-workspaces.md](research-workspaces.md) and [research-run-history.md](research-run-history.md).
- **Exports:** CSV and PDF exports preserve valid zeros, explicit missingness, UTC timestamps, and OpenAQ attributions. See [export-methodology.md](export-methodology.md).
- **AI-Ready Interfaces:** External/local AI summarization remains disabled by default; deterministic statistical audits remain the sole source of truth. See [ai-integration-architecture.md](ai-integration-architecture.md).
