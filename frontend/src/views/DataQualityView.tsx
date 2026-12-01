import React, { useCallback, useEffect, useState } from "react";
import { Download, Info } from "lucide-react";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { ApiClientError, isAbortError } from "../api/client";
import type { ProvenanceMetadata, QualityAuditReport } from "../api/types";
import { MetricCard } from "../components/MetricCard";
import { ProvenancePanel } from "../components/ProvenancePanel";
import { EmptyState, ErrorBanner, LoadingSkeleton } from "../components/StateViews";
import { useWorkbench } from "../context/WorkbenchContext";
import { formatDurationSeconds, formatNumber, formatTimestamp, toUtcIsoOrUndefined } from "../utils/format";

export const DataQualityView: React.FC = () => {
  const {
    client,
    selectedStation,
    selectedSensor,
    setActiveSection,
    displayTimezone,
    sourceMode,
    queryWindow,
  } = useWorkbench();

  const [gapMultiplier, setGapMultiplier] = useState(1.5);
  const [staleAfterHours, setStaleAfterHours] = useState(24);
  const [showMethodology, setShowMethodology] = useState(false);

  const [report, setReport] = useState<QualityAuditReport | null>(null);
  const [provenance, setProvenance] = useState<ProvenanceMetadata | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<ApiClientError | null>(null);

  const runAudit = useCallback(
    (signal?: AbortSignal) => {
      if (!selectedSensor) return;
      setLoading(true);
      setError(null);
      const isSubDaily = queryWindow.data === "measurements" || queryWindow.data === "hours";
      client
        .runCustomQualityAudit(
          selectedSensor.id,
          { gap_multiplier: gapMultiplier, stale_after_hours: staleAfterHours },
          {
            source: sourceMode,
            data: queryWindow.data,
            datetime_from: isSubDaily ? toUtcIsoOrUndefined(queryWindow.datetimeFrom) : undefined,
            datetime_to: isSubDaily ? toUtcIsoOrUndefined(queryWindow.datetimeTo) : undefined,
            date_from: !isSubDaily && queryWindow.dateFrom ? queryWindow.dateFrom : undefined,
            date_to: !isSubDaily && queryWindow.dateTo ? queryWindow.dateTo : undefined,
            limit: queryWindow.limit,
          },
          signal
        )
        .then((res) => {
          setReport(res.data);
          setProvenance(res.provenance);
          setLoading(false);
        })
        .catch((err: unknown) => {
          if (isAbortError(err)) return;
          setError(
            err instanceof ApiClientError
              ? err
              : new ApiClientError(err instanceof Error ? err.message : "Quality audit failed.")
          );
          setLoading(false);
        });
    },
    [client, selectedSensor, gapMultiplier, staleAfterHours, sourceMode, queryWindow]
  );

  useEffect(() => {
    const controller = new AbortController();
    runAudit(controller.signal);
    return () => controller.abort();
  }, [runAudit]);

  if (!selectedStation || !selectedSensor) {
    return (
      <EmptyState
        title="Select a Sensor for Data Quality Auditing"
        description="Pick a monitoring station and sensor channel first to evaluate completeness, valid zeros vs. missing intervals, duplicates, and sampling gaps."
        actionLabel="Explore Stations"
        onAction={() => setActiveSection("explore")}
      />
    );
  }

  return (
    <div className="space-y-6">
      <section className="rounded-lg border border-borderline bg-panel p-4">
        <div className="flex flex-wrap items-end justify-between gap-4">
          <div className="flex flex-wrap items-end gap-4 text-xs">
            <label className="flex flex-col gap-1 text-muted">
              <span>Gap Multiplier (x median cadence)</span>
              <input
                type="number"
                min={1.1}
                max={10}
                step={0.1}
                value={gapMultiplier}
                onChange={(e) => setGapMultiplier(Number(e.target.value) || 1.5)}
                className="w-32 rounded border border-borderline bg-surface px-2.5 py-1.5 font-mono text-ink"
              />
            </label>
            <label className="flex flex-col gap-1 text-muted">
              <span>Stale Threshold (hours)</span>
              <input
                type="number"
                min={1}
                max={8760}
                step={1}
                value={staleAfterHours}
                onChange={(e) => setStaleAfterHours(Number(e.target.value) || 24)}
                className="w-32 rounded border border-borderline bg-surface px-2.5 py-1.5 font-mono text-ink"
              />
            </label>
            <button
              type="button"
              onClick={() => runAudit()}
              className="rounded-md border border-cyanlab/40 bg-cyanlab/10 px-3 py-1.5 font-semibold text-cyanlab hover:bg-cyanlab/20"
            >
              Re-run Quality Audit
            </button>
          </div>

          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              onClick={() =>
                client.downloadSensorCsv(selectedSensor.id, {
                  dataset: "quality",
                  source: sourceMode,
                  data: queryWindow.data,
                  display_timezone: displayTimezone,
                })
              }
              className="inline-flex items-center gap-1.5 rounded-md border border-borderline bg-surface px-3 py-1.5 text-xs font-medium text-ink hover:border-cyanlab"
            >
              <Download className="h-3.5 w-3.5 text-cyanlab" aria-hidden="true" />
              Export Quality CSV
            </button>
            <button
              type="button"
              onClick={() => setShowMethodology((v) => !v)}
            className="inline-flex items-center gap-1.5 rounded-md border border-borderline bg-surface px-3 py-1.5 text-xs font-medium text-ink hover:border-cyanlab"
          >
            <Info className="h-3.5 w-3.5 text-cyanlab" aria-hidden="true" />
            {showMethodology ? "Hide Scoring Formula" : "Explain Scoring Methodology"}
          </button>
          </div>
        </div>

        {showMethodology && report && (
          <div className="mt-4 rounded-md border border-borderline bg-surface p-3.5 text-xs text-muted">
            <div className="font-semibold text-ink">Quality Scoring Formula</div>
            <p className="mt-1">{report.score_formula_note}</p>
            <p className="mt-1">
              Valid 0.0 measurements are explicitly preserved as valid observations and never
              counted toward missingness.
            </p>
          </div>
        )}
      </section>

      {error && (
        <ErrorBanner
          title="Quality Audit Error"
          message={error.message}
          errorCode={error.errorCode}
          onRetry={() => runAudit()}
        />
      )}

      {loading && <LoadingSkeleton rows={5} label="Auditing measurement quality..." />}

      {!loading && report && (
        <>
          <section className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <MetricCard
              label="Overall Quality Score"
              value={`${formatNumber(report.overall_score, 1)}`}
              unit="/ 100"
              accent={
                report.overall_score >= 75 ? "green" : report.overall_score >= 50 ? "amber" : "rose"
              }
              subtitle={`Grade: ${report.quality_grade.toUpperCase()}`}
            />
            <MetricCard
              label="Missing Coverage"
              value={`${formatNumber(report.counts.missing_value_percentage, 2)}%`}
              accent={report.counts.missing_value_percentage > 25 ? "amber" : "green"}
              subtitle={`${report.counts.missing_expected_buckets_count} absent buckets · ${report.counts.missing_value_records_count} missing rows`}
            />
            <MetricCard
              label="Valid Zero Readings"
              value={report.counts.valid_zero_count}
              accent="cyan"
              subtitle={`Preserved as valid (flatline runs: ${report.counts.flatline_zero_runs_count})`}
            />
            <MetricCard
              label="Duplicates & Invalid"
              value={
                report.counts.duplicate_exact_count +
                report.counts.duplicate_conflicting_count +
                report.counts.invalid_timestamp_count +
                report.counts.negative_value_count
              }
              accent="neutral"
              subtitle={`Exact dup: ${report.counts.duplicate_exact_count} · Conflict: ${report.counts.duplicate_conflicting_count} · Bad TS: ${report.counts.invalid_timestamp_count}`}
            />
          </section>

          {/* 5 Sub-Score Chart & Table */}
          <div className="grid gap-6 lg:grid-cols-12">
            <section className="rounded-lg border border-borderline bg-panel p-5 lg:col-span-6">
              <h3 className="mb-4 text-sm font-semibold text-ink">
                Quality Dimension Sub-Scores (0–100)
              </h3>
              <div className="h-64 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={report.metric_scores} layout="vertical" margin={{ left: 30 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="rgba(148,163,184,0.18)" />
                    <XAxis type="number" domain={[0, 100]} tick={{ fontSize: 11, fill: "#94a3b8" }} />
                    <YAxis
                      type="category"
                      dataKey="name"
                      width={130}
                      tick={{ fontSize: 11, fill: "#94a3b8" }}
                    />
                    <Tooltip
                      contentStyle={{
                        backgroundColor: "#090b0e",
                        borderColor: "#252b36",
                        fontSize: "12px",
                      }}
                    />
                    <Bar dataKey="score" name="Score" fill="#34d399" radius={[0, 4, 4, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </section>

            <section className="rounded-lg border border-borderline bg-panel p-5 lg:col-span-6">
              <h3 className="mb-3 text-sm font-semibold text-ink">
                Temporal Cadence & Unit Diagnostics
              </h3>
              <dl className="grid grid-cols-2 gap-3 text-xs">
                <div className="rounded bg-surface p-3">
                  <dt className="text-muted">Expected Interval</dt>
                  <dd className="mt-1 font-mono text-ink">
                    {formatDurationSeconds(report.temporal_coverage.expected_interval_seconds)} (
                    {report.temporal_coverage.interval_source})
                  </dd>
                </div>
                <div className="rounded bg-surface p-3">
                  <dt className="text-muted">Observed Median Cadence</dt>
                  <dd className="mt-1 font-mono text-ink">
                    {formatDurationSeconds(report.temporal_coverage.observed_interval_median_seconds)}
                  </dd>
                </div>
                <div className="rounded bg-surface p-3">
                  <dt className="text-muted">Freshness</dt>
                  <dd className="mt-1 font-mono text-ink">
                    {formatDurationSeconds(report.temporal_coverage.freshness_seconds)} (
                    {report.temporal_coverage.is_stale ? "Stale" : "Current"})
                  </dd>
                </div>
                <div className="rounded bg-surface p-3">
                  <dt className="text-muted">Units Observed</dt>
                  <dd className="mt-1 font-mono text-ink">
                    {report.normalized_units_observed.join(", ") || "Unavailable"} (inconsistent:{" "}
                    {report.counts.inconsistent_unit_count})
                  </dd>
                </div>
              </dl>

              <h4 className="mb-2 mt-4 text-xs font-semibold uppercase tracking-wider text-muted">
                Actionable Quality Flags ({report.issues.length})
              </h4>
              <div className="max-h-48 space-y-2 overflow-y-auto">
                {report.issues.map((issue, idx) => (
                  <div
                    key={`${issue.code}-${idx}`}
                    className="rounded border border-borderline bg-surface p-2.5 text-xs"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-mono font-semibold text-ink">{issue.code}</span>
                      <span
                        className={`rounded px-1.5 py-0.5 text-[10px] uppercase ${
                          issue.severity === "critical"
                            ? "bg-rose-500/15 text-rose-400"
                            : issue.severity === "warning"
                              ? "bg-amber-500/15 text-amber-400"
                              : "bg-cyanlab/15 text-cyanlab"
                        }`}
                      >
                        {issue.severity}
                      </span>
                    </div>
                    <p className="mt-1 text-muted">{issue.message}</p>
                  </div>
                ))}
              </div>
            </section>
          </div>

          {/* Ranked Sampling Gaps Table */}
          <section className="overflow-hidden rounded-lg border border-borderline bg-panel">
            <div className="border-b border-borderline px-4 py-3 text-xs font-semibold uppercase tracking-wider text-muted">
              Detected Sampling Gaps ({report.total_gaps_count})
            </div>
            {report.gaps.length === 0 ? (
              <p className="p-4 text-xs text-muted">No sampling gaps exceeded {gapMultiplier}x cadence.</p>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className="border-b border-borderline bg-surface/60 text-[11px] uppercase text-muted">
                    <tr>
                      <th className="px-4 py-2.5">Gap Start ({displayTimezone})</th>
                      <th className="px-4 py-2.5">Gap End ({displayTimezone})</th>
                      <th className="px-4 py-2.5">Duration</th>
                      <th className="px-4 py-2.5">Est. Missing Intervals</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-borderline">
                    {report.gaps.map((gap, i) => (
                      <tr key={`${gap.start_utc}-${i}`}>
                        <td className="px-4 py-2.5 font-mono text-muted">
                          {formatTimestamp(gap.start_utc, displayTimezone)}
                        </td>
                        <td className="px-4 py-2.5 font-mono text-muted">
                          {formatTimestamp(gap.end_utc, displayTimezone)}
                        </td>
                        <td className="px-4 py-2.5 font-mono text-ink">
                          {formatDurationSeconds(gap.duration_seconds)}
                        </td>
                        <td className="px-4 py-2.5 font-mono text-amber-400">
                          {gap.missing_intervals_estimated}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>
        </>
      )}

      <ProvenancePanel provenance={provenance} timezone={displayTimezone} />
    </div>
  );
};
