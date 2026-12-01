# Anomaly Detection Methodology — AirScope Lab

**Module:** `backend/app/anomalies/` (`schemas.py`, `detector.py`)

---

## 1. Scientific & Epistemic Boundaries

- All methods in `backend/app/anomalies/` are **unsupervised statistical screening heuristics**.
- Every flagged observation is emitted with `classification = "statistical_flag_requires_investigation"`.
- AirScope Lab **never** automatically labels statistical outliers as sensor hardware failures, and **never** derives medical, clinical, or regulatory health-risk conclusions from anomaly counts.
- No machine-learning models are claimed or active in Phase 3.

---

## 2. Pre-Processing Rules

1. Missing (`is_missing=True`), non-finite (`NaN`/`Inf`), and invalid-timestamp records are excluded before computing distribution statistics and counted in `skipped_missing_or_invalid_count`.
2. Valid `0.0` observations are retained in the evaluated sample.
3. Remaining points are sorted chronologically in UTC, with `timestamp_display` formatted in `UTC` or `Asia/Kolkata` (`+05:30`) as requested.
4. If `valid_samples_evaluated < min_samples` (default `10`, configurable `>= 3`), all configured methods return `status = "skipped_insufficient_samples"` with `0` flags.

---

## 3. Implemented Statistical Methods

### 3.1 Tukey Interquartile Range (`iqr`)
- Computes $Q_1 = P_{25}$, $Q_3 = P_{75}$, and $\text{IQR} = Q_3 - Q_1$.
- Flags $x_i$ if $x_i < Q_1 - k \cdot \text{IQR}$ or $x_i > Q_3 + k \cdot \text{IQR}$ (default $k = 1.5$).
- **Zero-dispersion guard:** If $\text{IQR} \le 10^{-12}$ (e.g., constant or >50%-tied series), returns `skipped_zero_dispersion` rather than flagging every non-median value.

### 3.2 Classical Z-Score (`zscore`)
- Computes sample mean $\mu$ and sample standard deviation $\sigma$ (`ddof=1`).
- Score: $|z_i| = |x_i - \mu| / \sigma$; flagged when $|z_i| > \tau_z$ (default `3.0`).
- **Zero-dispersion guard:** If $\sigma \le 10^{-12}$, returns `skipped_zero_dispersion`.
- **Limitation:** Sensitive to heavily right-skewed air-quality distributions and extreme spikes inflating $\mu$ and $\sigma$.

### 3.3 Modified Z-Score via MAD (`modified_zscore`)
- Uses median $\tilde{x}$ and Median Absolute Deviation $\text{MAD} = \text{median}(|x_i - \tilde{x}|)$ (Iglewicz & Hoaglin, 1993):
  $$|M_i| = \left|\frac{0.6745 (x_i - \tilde{x})}{\text{MAD}}\right|$$
- Flagged when $|M_i| > \tau_M$ (default `3.5`).
- **Zero-dispersion guard:** If $\text{MAD} \le 10^{-12}$, returns `skipped_zero_dispersion`.
- **Strength:** Substantially more robust than classical Z-score on skewed environmental data.

### 3.4 Rolling-Window Deviation (`rolling`)
- Uses a centered rolling window of size $W_{\text{eff}} = \min(\text{rolling\_window}, N)$ (default `24`) with `min_periods = max(3, min(W_eff, max(3, W_eff // 2)))`.
- Computes local rolling mean $\mu_t$ and local rolling SD $\sigma_t$ (`ddof=1`).
- Flagged when $|(x_t - \mu_t) / \sigma_t| > \tau_{\text{roll}}$ (default `3.0`) for windows where $\sigma_t > 10^{-12}$.
- **Limitation:** Centered windows use both preceding and succeeding points; suitable for retrospective historical auditing, not causal real-time alerting.
