# Historical Analytics Methodology — AirScope Lab

**Module:** `backend/app/analytics/` (`schemas.py`, `engine.py`)

---

## 1. Timezone Alignment (UTC Core, Optional IST Display)

- All ingested measurements are stored and processed internally in **UTC**.
- When `display_timezone="Asia/Kolkata"` is requested, AirScope Lab aligns `hourly`, `daily`, and `monthly` bucket boundaries to Indian Standard Time (`UTC+05:30`) before converting each bucket start back to canonical UTC (`bucket_start_utc`) alongside `bucket_start_display` and `bucket_label`.
- Why this matters for India-first research: Indian daily pollution cycles align with local midnight (`00:00 IST = 18:30 UTC` prior day), preventing artificial splitting of evening/morning peaks across UTC day boundaries.

---

## 2. Aggregations & Distribution Statistics

- **Bucket Metrics (`hourly`, `daily`, `monthly`):** Each bucket reports `count`, `missing_count`, `valid_zero_count`, `min`, `max`, `mean`, `median`, and sample `std` (`ddof=1`, `0.0` when `count == 1`).
- **Overall Distribution (`DistributionStats`):** Computes `count`, `missing_count`, `valid_zero_count`, `min`, `max`, `mean`, `median`, `std`, and percentiles `p10`, `p25`, `p75`, `p90`, `p95` across valid finite observations.
- Missing observations are never interpolated or converted to `0.0` during aggregation.

---

## 3. Trend & Period-over-Period Comparison

### 3.1 Trend Summary (`TrendSummary`)
- Fits an ordinary least-squares (OLS) regression (`scipy.stats.linregress`) of bucket mean concentration against elapsed days since the first non-empty bucket.
- Requires at least **3** non-empty buckets (`direction="insufficient_data"` otherwise).
- Reports `slope_per_day`, `r_squared`, and `direction` (`increasing`, `decreasing`, or `stable` when $|\text{slope}| < 10^{-4} \cdot \max(1, \overline{|y|})$).
- **Limitation:** Linear OLS slopes summarize monotonic net drift over the selected window and do not capture seasonality, diurnal cycles, or non-linear regime shifts.

### 3.2 Period-over-Period Comparison (`PeriodComparison`)
- Splits chronologically sorted valid observations into equal-count earlier half (`baseline`) and recent half (`recent`) when at least 2 valid observations exist.
- Reports `baseline_mean`, `recent_mean`, `absolute_delta = recent_mean - baseline_mean`, and `percent_change` (`None` when `|baseline_mean| <= 1e-12` to avoid division by zero).
- **Limitation:** Equal-count splitting can span uneven calendar durations when sampling gaps are large; always inspect `counts` and `coverage_percentage` alongside deltas.
