"""Explainable statistical anomaly screening (IQR, Z-score, Modified Z-score, Rolling)."""

from __future__ import annotations

import math
from collections import Counter
from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Literal
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

from app.anomalies.schemas import (
    AnomalyConfig,
    AnomalyDetectionReport,
    AnomalyMethod,
    AnomalyRecord,
    MethodSummary,
)
from app.ingestion.schemas import NormalizedMeasurement

_IST = ZoneInfo("Asia/Kolkata")


def _as_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def _format_display_ts(dt_utc: datetime, tz_name: Literal["UTC", "Asia/Kolkata"]) -> str:
    if tz_name == "Asia/Kolkata":
        return dt_utc.astimezone(_IST).isoformat()
    return dt_utc.astimezone(UTC).isoformat()


def _extract_valid_points(
    records: Sequence[NormalizedMeasurement],
) -> tuple[list[tuple[datetime, NormalizedMeasurement]], int]:
    """Extract chronologically sorted valid finite points without mutating input."""
    valid: list[tuple[datetime, NormalizedMeasurement]] = []
    skipped = 0
    for rec in records:
        dt = _as_utc(rec.datetime_from_utc)
        val = rec.normalized_value
        if (
            dt is None
            or "missing_or_invalid_timestamp" in rec.quality_flags
            or rec.is_missing
            or val is None
            or not math.isfinite(val)
        ):
            skipped += 1
            continue
        valid.append((dt, rec))
    valid.sort(key=lambda item: item[0])
    return valid, skipped


def _run_iqr(
    points: list[tuple[datetime, NormalizedMeasurement]],
    values: np.ndarray,
    cfg: AnomalyConfig,
) -> tuple[MethodSummary, list[AnomalyRecord]]:
    q1 = float(np.percentile(values, 25))
    q3 = float(np.percentile(values, 75))
    iqr = q3 - q1
    if iqr <= 1e-12:
        return (
            MethodSummary(
                method="iqr",
                status="skipped_zero_dispersion",
                flagged_count=0,
                threshold=cfg.iqr_multiplier,
                parameters={"q1": round(q1, 4), "q3": round(q3, 4), "iqr": round(iqr, 4)},
                note="Interquartile range is zero (constant or near-constant middle 50%); skipped.",
            ),
            [],
        )

    lower = q1 - cfg.iqr_multiplier * iqr
    upper = q3 + cfg.iqr_multiplier * iqr
    flags: list[AnomalyRecord] = []

    for (dt_utc, rec), val in zip(points, values, strict=True):
        val_f = float(val)
        if val_f > upper or val_f < lower:
            direction: Literal["high", "low"] = "high" if val_f > upper else "low"
            distance = (val_f - q3) / iqr if direction == "high" else (q1 - val_f) / iqr
            flags.append(
                AnomalyRecord(
                    timestamp_utc=dt_utc,
                    timestamp_display=_format_display_ts(dt_utc, cfg.display_timezone),
                    display_timezone=cfg.display_timezone,
                    original_value=rec.raw_value,
                    raw_unit=rec.raw_unit,
                    normalized_value=val_f,
                    normalized_unit=rec.normalized_unit,
                    method="iqr",
                    score=round(distance, 4),
                    threshold=cfg.iqr_multiplier,
                    direction=direction,
                    explanation=(
                        f"Value {val_f:.4g} {rec.normalized_unit} lies outside IQR fence "
                        f"[{lower:.4g}, {upper:.4g}] (Q1={q1:.4g}, Q3={q3:.4g}, IQR={iqr:.4g})."
                    ),
                )
            )

    return (
        MethodSummary(
            method="iqr",
            status="completed",
            flagged_count=len(flags),
            threshold=cfg.iqr_multiplier,
            parameters={
                "q1": round(q1, 4),
                "q3": round(q3, 4),
                "iqr": round(iqr, 4),
                "lower_fence": round(lower, 4),
                "upper_fence": round(upper, 4),
            },
            note=(
                f"Evaluated {len(points)} samples using Tukey IQR multiplier {cfg.iqr_multiplier}."
            ),
        ),
        flags,
    )


def _run_zscore(
    points: list[tuple[datetime, NormalizedMeasurement]],
    values: np.ndarray,
    cfg: AnomalyConfig,
) -> tuple[MethodSummary, list[AnomalyRecord]]:
    mean = float(np.mean(values))
    std = float(np.std(values, ddof=1)) if len(values) > 1 else 0.0
    if std <= 1e-12:
        return (
            MethodSummary(
                method="zscore",
                status="skipped_zero_dispersion",
                flagged_count=0,
                threshold=cfg.zscore_threshold,
                parameters={"mean": round(mean, 4), "std": 0.0},
                note="Standard deviation is zero (constant series); Z-score screening skipped.",
            ),
            [],
        )

    flags: list[AnomalyRecord] = []
    for (dt_utc, rec), val in zip(points, values, strict=True):
        val_f = float(val)
        z = (val_f - mean) / std
        if abs(z) > cfg.zscore_threshold:
            direction: Literal["high", "low"] = "high" if z > 0 else "low"
            flags.append(
                AnomalyRecord(
                    timestamp_utc=dt_utc,
                    timestamp_display=_format_display_ts(dt_utc, cfg.display_timezone),
                    display_timezone=cfg.display_timezone,
                    original_value=rec.raw_value,
                    raw_unit=rec.raw_unit,
                    normalized_value=val_f,
                    normalized_unit=rec.normalized_unit,
                    method="zscore",
                    score=round(abs(z), 4),
                    threshold=cfg.zscore_threshold,
                    direction=direction,
                    explanation=(
                        f"Value {val_f:.4g} {rec.normalized_unit} has |z|={abs(z):.2f} > "
                        f"{cfg.zscore_threshold} (mean={mean:.4g}, sd={std:.4g})."
                    ),
                )
            )

    return (
        MethodSummary(
            method="zscore",
            status="completed",
            flagged_count=len(flags),
            threshold=cfg.zscore_threshold,
            parameters={"mean": round(mean, 4), "std": round(std, 4)},
            note=f"Evaluated {len(points)} samples; assumes approximate symmetry around mean.",
        ),
        flags,
    )


def _run_modified_zscore(
    points: list[tuple[datetime, NormalizedMeasurement]],
    values: np.ndarray,
    cfg: AnomalyConfig,
) -> tuple[MethodSummary, list[AnomalyRecord]]:
    median = float(np.median(values))
    mad = float(np.median(np.abs(values - median)))
    if mad <= 1e-12:
        return (
            MethodSummary(
                method="modified_zscore",
                status="skipped_zero_dispersion",
                flagged_count=0,
                threshold=cfg.modified_zscore_threshold,
                parameters={"median": round(median, 4), "mad": 0.0},
                note="Median Absolute Deviation (MAD) is zero; modified Z-score skipped.",
            ),
            [],
        )

    flags: list[AnomalyRecord] = []
    for (dt_utc, rec), val in zip(points, values, strict=True):
        val_f = float(val)
        mz = 0.6745 * (val_f - median) / mad
        if abs(mz) > cfg.modified_zscore_threshold:
            direction: Literal["high", "low"] = "high" if mz > 0 else "low"
            flags.append(
                AnomalyRecord(
                    timestamp_utc=dt_utc,
                    timestamp_display=_format_display_ts(dt_utc, cfg.display_timezone),
                    display_timezone=cfg.display_timezone,
                    original_value=rec.raw_value,
                    raw_unit=rec.raw_unit,
                    normalized_value=val_f,
                    normalized_unit=rec.normalized_unit,
                    method="modified_zscore",
                    score=round(abs(mz), 4),
                    threshold=cfg.modified_zscore_threshold,
                    direction=direction,
                    explanation=(
                        f"Value {val_f:.4g} {rec.normalized_unit} has robust modified Z-score "
                        f"|M|={abs(mz):.2f} > {cfg.modified_zscore_threshold} "
                        f"(median={median:.4g}, MAD={mad:.4g})."
                    ),
                )
            )

    return (
        MethodSummary(
            method="modified_zscore",
            status="completed",
            flagged_count=len(flags),
            threshold=cfg.modified_zscore_threshold,
            parameters={"median": round(median, 4), "mad": round(mad, 4)},
            note="Iglewicz-Hoaglin MAD-based screening (robust for skewed air-quality series).",
        ),
        flags,
    )


def _run_rolling(
    points: list[tuple[datetime, NormalizedMeasurement]],
    values: np.ndarray,
    cfg: AnomalyConfig,
) -> tuple[MethodSummary, list[AnomalyRecord]]:
    effective_win = min(cfg.rolling_window, len(values))
    min_periods = max(3, min(effective_win, max(3, effective_win // 2)))
    series = pd.Series(values, dtype=float)
    rolling_mean = series.rolling(window=effective_win, center=True, min_periods=min_periods).mean()
    rolling_std = series.rolling(window=effective_win, center=True, min_periods=min_periods).std(
        ddof=1
    )

    valid_windows = int((rolling_std.fillna(0.0) > 1e-12).sum())
    if valid_windows == 0:
        return (
            MethodSummary(
                method="rolling",
                status="skipped_zero_dispersion",
                flagged_count=0,
                threshold=cfg.rolling_z_threshold,
                parameters={"window": effective_win, "min_periods": min_periods},
                note="All rolling windows had zero local dispersion; skipped.",
            ),
            [],
        )

    flags: list[AnomalyRecord] = []
    for idx, (dt_utc, rec) in enumerate(points):
        loc_mean = rolling_mean.iloc[idx]
        loc_std = rolling_std.iloc[idx]
        if pd.isna(loc_mean) or pd.isna(loc_std) or float(loc_std) <= 1e-12:
            continue
        val_f = float(values[idx])
        score = (val_f - float(loc_mean)) / float(loc_std)
        if abs(score) > cfg.rolling_z_threshold:
            direction: Literal["high", "low"] = "high" if score > 0 else "low"
            flags.append(
                AnomalyRecord(
                    timestamp_utc=dt_utc,
                    timestamp_display=_format_display_ts(dt_utc, cfg.display_timezone),
                    display_timezone=cfg.display_timezone,
                    original_value=rec.raw_value,
                    raw_unit=rec.raw_unit,
                    normalized_value=val_f,
                    normalized_unit=rec.normalized_unit,
                    method="rolling",
                    score=round(abs(score), 4),
                    threshold=cfg.rolling_z_threshold,
                    direction=direction,
                    explanation=(
                        f"Value {val_f:.4g} {rec.normalized_unit} deviates locally by "
                        f"{abs(score):.2f} rolling SDs (window={effective_win}, "
                        f"local_mean={float(loc_mean):.4g}, local_sd={float(loc_std):.4g})."
                    ),
                )
            )

    return (
        MethodSummary(
            method="rolling",
            status="completed",
            flagged_count=len(flags),
            threshold=cfg.rolling_z_threshold,
            parameters={"window": effective_win, "min_periods": min_periods},
            note=f"Centered rolling deviation over window={effective_win} observations.",
        ),
        flags,
    )


def detect_anomalies(
    records: Sequence[NormalizedMeasurement],
    *,
    sensor_id: int | None = None,
    config: AnomalyConfig | None = None,
) -> AnomalyDetectionReport:
    """Run configured statistical anomaly screening over normalized measurements."""
    cfg = config or AnomalyConfig()
    valid_points, skipped_count = _extract_valid_points(records)
    param_counts = Counter(r.parameter_name for _, r in valid_points if r.parameter_name)
    dominant_param = param_counts.most_common(1)[0][0] if param_counts else None

    unique_methods: list[AnomalyMethod] = list(dict.fromkeys(cfg.methods))
    if len(valid_points) < cfg.min_samples:
        summaries = [
            MethodSummary(
                method=method,
                status="skipped_insufficient_samples",
                flagged_count=0,
                threshold=getattr(
                    cfg,
                    {
                        "iqr": "iqr_multiplier",
                        "zscore": "zscore_threshold",
                        "modified_zscore": "modified_zscore_threshold",
                        "rolling": "rolling_z_threshold",
                    }[method],
                ),
                parameters={"min_samples": cfg.min_samples, "available_samples": len(valid_points)},
                note=(
                    f"Only {len(valid_points)} valid samples available; minimum required is "
                    f"{cfg.min_samples}."
                ),
            )
            for method in unique_methods
        ]
        return AnomalyDetectionReport(
            sensor_id=sensor_id,
            parameter_name=dominant_param,
            total_records_received=len(records),
            valid_samples_evaluated=len(valid_points),
            skipped_missing_or_invalid_count=skipped_count,
            display_timezone=cfg.display_timezone,
            method_summaries=summaries,
            anomalies=[],
        )

    values = np.array([float(rec.normalized_value) for _, rec in valid_points], dtype=float)
    runners = {
        "iqr": _run_iqr,
        "zscore": _run_zscore,
        "modified_zscore": _run_modified_zscore,
        "rolling": _run_rolling,
    }

    summaries: list[MethodSummary] = []
    all_flags: list[AnomalyRecord] = []
    for method in unique_methods:
        summary, method_flags = runners[method](valid_points, values, cfg)
        summaries.append(summary)
        all_flags.extend(method_flags)

    all_flags.sort(key=lambda r: (r.timestamp_utc, r.method))
    return AnomalyDetectionReport(
        sensor_id=sensor_id,
        parameter_name=dominant_param,
        total_records_received=len(records),
        valid_samples_evaluated=len(valid_points),
        skipped_missing_or_invalid_count=skipped_count,
        display_timezone=cfg.display_timezone,
        method_summaries=summaries,
        anomalies=all_flags,
    )
