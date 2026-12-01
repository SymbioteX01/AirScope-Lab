"""Explainable Data Quality Auditor for environmental sensor time series."""

from __future__ import annotations

import math
from collections import Counter, defaultdict
from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Literal

import numpy as np

from app.ingestion.schemas import NormalizedMeasurement
from app.quality.schemas import (
    GapInterval,
    MetricScore,
    QualityAuditReport,
    QualityConfig,
    QualityCounts,
    QualityIssue,
    TemporalCoverageSummary,
)

_ALLOW_NEGATIVE_PARAMETERS = {"temperature", "temp", "dew_point", "atemp"}


def _as_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def _grade_from_score(
    score: float, *, valid_count: int
) -> Literal["excellent", "good", "fair", "poor", "insufficient_data"]:
    if valid_count == 0:
        return "insufficient_data"
    if score >= 90.0:
        return "excellent"
    if score >= 75.0:
        return "good"
    if score >= 50.0:
        return "fair"
    return "poor"


def _infer_expected_interval(
    sorted_timestamps: list[datetime], configured: float | None
) -> tuple[float | None, Literal["configured", "inferred_median", "unavailable"]]:
    if configured is not None:
        return configured, "configured"
    if len(sorted_timestamps) < 2:
        return None, "unavailable"
    deltas = [
        (sorted_timestamps[i] - sorted_timestamps[i - 1]).total_seconds()
        for i in range(1, len(sorted_timestamps))
    ]
    positive_deltas = [d for d in deltas if d > 0]
    if not positive_deltas:
        return None, "unavailable"
    return float(np.median(positive_deltas)), "inferred_median"


def audit_measurements(
    records: Sequence[NormalizedMeasurement],
    *,
    sensor_id: int | None = None,
    config: QualityConfig | None = None,
    window_start_utc: datetime | None = None,
    window_end_utc: datetime | None = None,
    reference_time_utc: datetime | None = None,
) -> QualityAuditReport:
    """Audit a sequence of NormalizedMeasurement records without discarding any input."""
    cfg = config or QualityConfig()
    ref_now = _as_utc(reference_time_utc) or datetime.now(UTC)
    win_start = _as_utc(window_start_utc)
    win_end = _as_utc(window_end_utc)

    total_received = len(records)
    if total_received == 0:
        empty_scores = [
            MetricScore(
                name=name,
                score=0.0,
                weight=weight,
                weighted_contribution=0.0,
                explanation="No records available for evaluation.",
            )
            for name, weight in [
                ("completeness", cfg.weights.completeness),
                ("temporal_regularity", cfg.weights.temporal_regularity),
                ("uniqueness", cfg.weights.uniqueness),
                ("validity", cfg.weights.validity),
                ("consistency_freshness", cfg.weights.consistency_freshness),
            ]
        ]
        return QualityAuditReport(
            sensor_id=sensor_id,
            parameter_name=None,
            overall_score=0.0,
            quality_grade="insufficient_data",
            score_formula_note=(
                "Weighted quality score = 0.35*completeness + 0.20*temporal_regularity + "
                "0.15*uniqueness + 0.20*validity + 0.10*consistency_freshness (default weights)."
            ),
            metric_scores=empty_scores,
            counts=QualityCounts(
                total_records_received=0,
                valid_records_count=0,
                valid_zero_count=0,
                missing_value_records_count=0,
                missing_expected_buckets_count=0,
                effective_expected_count=0,
                missing_value_percentage=100.0,
                duplicate_exact_count=0,
                duplicate_conflicting_count=0,
                invalid_timestamp_count=0,
                negative_value_count=0,
                suspicious_extreme_count=0,
                inconsistent_unit_count=0,
                flatline_zero_runs_count=0,
            ),
            temporal_coverage=TemporalCoverageSummary(
                temporal_coverage_percentage=0.0,
                expected_interval_seconds=cfg.expected_interval_seconds,
                interval_source="configured" if cfg.expected_interval_seconds else "unavailable",
            ),
            issues=[
                QualityIssue(
                    code="empty_dataset",
                    severity="critical",
                    count=0,
                    message="No measurement records were supplied for the requested scope.",
                )
            ],
        )

    param_counts = Counter(r.parameter_name for r in records if r.parameter_name)
    dominant_param = param_counts.most_common(1)[0][0] if param_counts else None

    raw_units = sorted({r.raw_unit for r in records if r.raw_unit})
    norm_units = sorted({r.normalized_unit for r in records if r.normalized_unit})
    dominant_norm_unit = (
        Counter(r.normalized_unit for r in records if r.normalized_unit).most_common(1)[0][0]
        if records
        else "unknown"
    )

    flag_counter: Counter[str] = Counter()
    invalid_ts_count = 0
    missing_value_records = 0
    negative_count = 0
    suspicious_extreme_count = 0
    inconsistent_unit_count = 0

    negative_samples: list[datetime] = []
    suspicious_samples: list[datetime] = []
    duplicate_samples: list[datetime] = []

    # Group valid-timestamp records by (from_utc, to_utc) for duplicate detection
    ts_groups: dict[tuple[datetime, datetime | None], list[NormalizedMeasurement]] = defaultdict(
        list
    )

    for rec in records:
        for flg in rec.quality_flags:
            flag_counter[flg] += 1

        if rec.normalized_unit == "unknown" or rec.normalized_unit != dominant_norm_unit:
            inconsistent_unit_count += 1

        dt_from = _as_utc(rec.datetime_from_utc)
        dt_to = _as_utc(rec.datetime_to_utc)

        ts_invalid = (
            dt_from is None
            or "missing_or_invalid_timestamp" in rec.quality_flags
            or (dt_to is not None and dt_to < dt_from)
            or (dt_from - ref_now).total_seconds() > cfg.future_skew_tolerance_seconds
        )
        if ts_invalid:
            invalid_ts_count += 1
        else:
            assert dt_from is not None
            ts_groups[(dt_from, dt_to)].append(rec)

        val = rec.normalized_value if rec.normalized_value is not None else rec.raw_value
        if rec.is_missing or val is None or not math.isfinite(val):
            missing_value_records += 1
            continue

        param_lower = (rec.parameter_name or "").lower()
        if (
            not cfg.allow_negative_values
            and param_lower not in _ALLOW_NEGATIVE_PARAMETERS
            and val < 0.0
        ):
            negative_count += 1
            if dt_from is not None and len(negative_samples) < 5:
                negative_samples.append(dt_from)

        upper = cfg.plausible_upper_bounds.get(param_lower)
        if upper is not None and val > upper:
            suspicious_extreme_count += 1
            if dt_from is not None and len(suspicious_samples) < 5:
                suspicious_samples.append(dt_from)

    dup_exact = 0
    dup_conflicting = 0
    unique_records: list[tuple[datetime, NormalizedMeasurement]] = []

    for (dt_from, _dt_to), grp in sorted(ts_groups.items(), key=lambda x: x[0][0]):
        unique_records.append((dt_from, grp[0]))
        if len(grp) > 1:
            distinct_vals = {
                (
                    r.is_missing,
                    r.normalized_value if r.normalized_value is not None else r.raw_value,
                )
                for r in grp
            }
            extra = len(grp) - 1
            if len(distinct_vals) == 1:
                dup_exact += extra
            else:
                dup_conflicting += extra
            if len(duplicate_samples) < 5:
                duplicate_samples.append(dt_from)

    valid_points: list[tuple[datetime, NormalizedMeasurement]] = [
        (dt, rec)
        for dt, rec in unique_records
        if not rec.is_missing
        and rec.normalized_value is not None
        and math.isfinite(rec.normalized_value)
    ]
    valid_records_count = len(valid_points)
    valid_zero_count = sum(1 for _, rec in valid_points if rec.is_zero)

    # Detect prolonged consecutive valid-zero flatline runs (informational only; zeros remain valid)
    flatline_zero_runs = 0
    consecutive_zeros = 0
    for _, rec in valid_points:
        if rec.is_zero:
            consecutive_zeros += 1
        else:
            if consecutive_zeros >= cfg.flatline_zero_run_threshold:
                flatline_zero_runs += 1
            consecutive_zeros = 0
    if consecutive_zeros >= cfg.flatline_zero_run_threshold:
        flatline_zero_runs += 1

    all_valid_ts = sorted({dt for dt, _ in unique_records})
    valid_non_missing_ts = [dt for dt, _ in valid_points]

    expected_interval, interval_source = _infer_expected_interval(
        valid_non_missing_ts or all_valid_ts,
        cfg.expected_interval_seconds,
    )

    deltas = [
        (valid_non_missing_ts[i] - valid_non_missing_ts[i - 1]).total_seconds()
        for i in range(1, len(valid_non_missing_ts))
    ]
    positive_deltas = [d for d in deltas if d > 0]
    median_delta = float(np.median(positive_deltas)) if positive_deltas else None
    p10_delta = float(np.percentile(positive_deltas, 10)) if positive_deltas else None
    p90_delta = float(np.percentile(positive_deltas, 90)) if positive_deltas else None

    observed_first = (
        valid_non_missing_ts[0]
        if valid_non_missing_ts
        else (all_valid_ts[0] if all_valid_ts else None)
    )
    observed_last = (
        valid_non_missing_ts[-1]
        if valid_non_missing_ts
        else (all_valid_ts[-1] if all_valid_ts else None)
    )

    effective_start = win_start or observed_first
    effective_end = win_end or observed_last

    gaps: list[GapInterval] = []
    if expected_interval is not None and expected_interval > 0 and len(valid_non_missing_ts) >= 2:
        gap_threshold = expected_interval * cfg.gap_multiplier
        for i in range(1, len(valid_non_missing_ts)):
            prev_dt = valid_non_missing_ts[i - 1]
            curr_dt = valid_non_missing_ts[i]
            delta_s = (curr_dt - prev_dt).total_seconds()
            if delta_s > gap_threshold:
                missing_est = max(1, round(delta_s / expected_interval) - 1)
                gaps.append(
                    GapInterval(
                        start_utc=prev_dt,
                        end_utc=curr_dt,
                        duration_seconds=round(delta_s, 2),
                        missing_intervals_estimated=missing_est,
                    )
                )
    gaps.sort(key=lambda g: g.duration_seconds, reverse=True)

    # Temporal coverage and expected bucket accounting
    if (
        expected_interval is not None
        and expected_interval > 0
        and effective_start is not None
        and effective_end is not None
        and effective_end >= effective_start
    ):
        span_seconds = (effective_end - effective_start).total_seconds()
        expected_buckets = max(
            len(valid_non_missing_ts),
            math.floor(span_seconds / expected_interval) + 1,
        )
        observed_buckets = len(
            {
                math.floor((dt - effective_start).total_seconds() / expected_interval)
                for dt in valid_non_missing_ts
                if dt >= effective_start and dt <= effective_end
            }
        )
        missing_expected_buckets = max(0, expected_buckets - observed_buckets)
        missing_pct = round(min(100.0, (missing_expected_buckets / expected_buckets) * 100.0), 2)
        coverage_pct = round(max(0.0, 100.0 - missing_pct), 2)
    else:
        expected_buckets = max(1, len(unique_records) or total_received)
        missing_expected_buckets = max(0, expected_buckets - valid_records_count)
        missing_pct = round(min(100.0, (missing_expected_buckets / expected_buckets) * 100.0), 2)
        coverage_pct = round(max(0.0, 100.0 - missing_pct), 2)

    freshness_seconds: float | None = None
    is_stale: bool | None = None
    if observed_last is not None:
        freshness_seconds = round(max(0.0, (ref_now - observed_last).total_seconds()), 2)
        is_stale = freshness_seconds > (cfg.stale_after_hours * 3600.0)

    # Sub-scores (0-100 each)
    completeness_score = round(coverage_pct, 2)

    total_gap_missing = sum(g.missing_intervals_estimated for g in gaps)
    if expected_buckets > 0 and valid_records_count > 0:
        regularity_score = round(
            max(0.0, 100.0 * (1.0 - min(1.0, total_gap_missing / expected_buckets))),
            2,
        )
    else:
        regularity_score = 0.0

    total_duplicates = dup_exact + dup_conflicting
    uniqueness_score = round(
        max(0.0, 100.0 * (1.0 - min(1.0, total_duplicates / total_received))),
        2,
    )

    invalid_records_total = invalid_ts_count + negative_count + suspicious_extreme_count
    validity_score = round(
        max(0.0, 100.0 * (1.0 - min(1.0, invalid_records_total / total_received))),
        2,
    )

    unit_penalty = min(60.0, (inconsistent_unit_count / total_received) * 100.0)
    if "unknown" in norm_units:
        unit_penalty = max(unit_penalty, 25.0)
    staleness_penalty = 30.0 if is_stale else 0.0
    consistency_freshness_score = round(max(0.0, 100.0 - unit_penalty - staleness_penalty), 2)

    w = cfg.weights
    overall_score = round(
        completeness_score * w.completeness
        + regularity_score * w.temporal_regularity
        + uniqueness_score * w.uniqueness
        + validity_score * w.validity
        + consistency_freshness_score * w.consistency_freshness,
        2,
    )
    if valid_records_count == 0:
        overall_score = 0.0

    metric_scores = [
        MetricScore(
            name="completeness",
            score=completeness_score,
            weight=w.completeness,
            weighted_contribution=round(completeness_score * w.completeness, 2),
            explanation=(
                f"{valid_records_count} valid observations (including {valid_zero_count} valid "
                f"zero readings) out of {expected_buckets} expected intervals "
                f"({missing_pct:.2f}% missing)."
            ),
        ),
        MetricScore(
            name="temporal_regularity",
            score=regularity_score,
            weight=w.temporal_regularity,
            weighted_contribution=round(regularity_score * w.temporal_regularity, 2),
            explanation=(
                f"{len(gaps)} sampling gaps exceeding {cfg.gap_multiplier}x expected cadence "
                f"(estimated {total_gap_missing} skipped intervals)."
            ),
        ),
        MetricScore(
            name="uniqueness",
            score=uniqueness_score,
            weight=w.uniqueness,
            weighted_contribution=round(uniqueness_score * w.uniqueness, 2),
            explanation=(
                f"{dup_exact} exact duplicates and {dup_conflicting} conflicting duplicates "
                f"across {total_received} input records."
            ),
        ),
        MetricScore(
            name="validity",
            score=validity_score,
            weight=w.validity,
            weighted_contribution=round(validity_score * w.validity, 2),
            explanation=(
                f"{invalid_ts_count} invalid timestamps, {negative_count} negative readings, "
                f"and {suspicious_extreme_count} values above operational upper bounds."
            ),
        ),
        MetricScore(
            name="consistency_freshness",
            score=consistency_freshness_score,
            weight=w.consistency_freshness,
            weighted_contribution=round(consistency_freshness_score * w.consistency_freshness, 2),
            explanation=(
                f"Normalized units observed: {norm_units}; "
                f"freshness={freshness_seconds}s (stale={is_stale})."
            ),
        ),
    ]

    issues: list[QualityIssue] = []
    if missing_expected_buckets > 0 or missing_value_records > 0:
        issues.append(
            QualityIssue(
                code="missing_observations",
                severity="critical" if missing_pct >= 50.0 else "warning",
                count=max(missing_expected_buckets, missing_value_records),
                message=(
                    f"{missing_pct:.2f}% missing coverage ({missing_value_records} explicit "
                    f"missing/NaN records, {missing_expected_buckets} absent intervals). "
                    "Valid 0.0 readings are NOT counted as missing."
                ),
            )
        )
    if valid_zero_count > 0:
        issues.append(
            QualityIssue(
                code="valid_zeros_preserved",
                severity="info",
                count=valid_zero_count,
                message=(
                    f"Preserved {valid_zero_count} explicit 0.0 measurement(s) as valid readings."
                ),
            )
        )
    if flatline_zero_runs > 0:
        issues.append(
            QualityIssue(
                code="prolonged_zero_flatline",
                severity="warning",
                count=flatline_zero_runs,
                message=(
                    f"Detected {flatline_zero_runs} run(s) of >= "
                    f"{cfg.flatline_zero_run_threshold} consecutive 0.0 values; inspect sensor "
                    "baseline/zero-drift."
                ),
            )
        )
    if total_duplicates > 0:
        issues.append(
            QualityIssue(
                code="duplicate_timestamps",
                severity="warning" if dup_conflicting == 0 else "critical",
                count=total_duplicates,
                message=(
                    f"Detected {dup_exact} exact and {dup_conflicting} conflicting duplicate "
                    "timestamp record(s)."
                ),
                sample_timestamps_utc=duplicate_samples,
            )
        )
    if invalid_ts_count > 0:
        issues.append(
            QualityIssue(
                code="invalid_timestamps",
                severity="critical",
                count=invalid_ts_count,
                message=(
                    f"{invalid_ts_count} record(s) had unparseable, inverted, or future timestamps."
                ),
            )
        )
    if negative_count > 0:
        issues.append(
            QualityIssue(
                code="negative_concentration_values",
                severity="warning",
                count=negative_count,
                message=(
                    f"{negative_count} negative concentration value(s) detected and preserved for "
                    "inspection."
                ),
                sample_timestamps_utc=negative_samples,
            )
        )
    if suspicious_extreme_count > 0:
        issues.append(
            QualityIssue(
                code="above_operational_ceiling",
                severity="warning",
                count=suspicious_extreme_count,
                message=(
                    f"{suspicious_extreme_count} value(s) exceeded operational screening ceiling "
                    "and were preserved as needing review (not deleted)."
                ),
                sample_timestamps_utc=suspicious_samples,
            )
        )
    if len(norm_units) > 1 or "unknown" in norm_units:
        issues.append(
            QualityIssue(
                code="inconsistent_or_unknown_units",
                severity="warning",
                count=inconsistent_unit_count,
                message=f"Observed multiple or unknown normalized units: {norm_units}.",
            )
        )
    if is_stale:
        issues.append(
            QualityIssue(
                code="stale_sensor_feed",
                severity="warning",
                count=1,
                message=(
                    f"Latest valid measurement is {round((freshness_seconds or 0.0) / 3600.0, 2)}h "
                    f"old (exceeds {cfg.stale_after_hours}h threshold)."
                ),
            )
        )

    return QualityAuditReport(
        sensor_id=sensor_id,
        parameter_name=dominant_param,
        overall_score=overall_score,
        quality_grade=_grade_from_score(overall_score, valid_count=valid_records_count),
        score_formula_note=(
            "Weighted quality score = "
            f"{w.completeness:.2f}*completeness + "
            f"{w.temporal_regularity:.2f}*temporal_regularity + "
            f"{w.uniqueness:.2f}*uniqueness + "
            f"{w.validity:.2f}*validity + "
            f"{w.consistency_freshness:.2f}*consistency_freshness. "
            "Thresholds are configurable operational heuristics, not regulatory standards."
        ),
        metric_scores=metric_scores,
        counts=QualityCounts(
            total_records_received=total_received,
            valid_records_count=valid_records_count,
            valid_zero_count=valid_zero_count,
            missing_value_records_count=missing_value_records,
            missing_expected_buckets_count=missing_expected_buckets,
            effective_expected_count=expected_buckets,
            missing_value_percentage=missing_pct,
            duplicate_exact_count=dup_exact,
            duplicate_conflicting_count=dup_conflicting,
            invalid_timestamp_count=invalid_ts_count,
            negative_value_count=negative_count,
            suspicious_extreme_count=suspicious_extreme_count,
            inconsistent_unit_count=inconsistent_unit_count,
            flatline_zero_runs_count=flatline_zero_runs,
        ),
        temporal_coverage=TemporalCoverageSummary(
            observed_first_utc=observed_first,
            observed_last_utc=observed_last,
            expected_interval_seconds=expected_interval,
            interval_source=interval_source,
            observed_interval_median_seconds=median_delta,
            observed_interval_p10_seconds=p10_delta,
            observed_interval_p90_seconds=p90_delta,
            temporal_coverage_percentage=coverage_pct,
            freshness_seconds=freshness_seconds,
            is_stale=is_stale,
        ),
        units_observed=raw_units,
        normalized_units_observed=norm_units,
        total_gaps_count=len(gaps),
        gaps=gaps[:50],
        issues=issues,
        record_flags_summary=dict(flag_counter),
    )
