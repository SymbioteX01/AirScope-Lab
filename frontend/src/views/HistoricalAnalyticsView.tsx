import React, { useCallback, useEffect, useState } from "react";
import { Download } from "lucide-react";
import {
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { ApiClientError, isAbortError } from "../api/client";
import type {
  AnalyticsGranularity,
  HistoricalAnalyticsReport,
  ProvenanceMetadata,
} from "../api/types";
import { MetricCard } from "../components/MetricCard";
import { ProvenancePanel } from "../components/ProvenancePanel";
import { EmptyState, ErrorBanner, LoadingSkeleton } from "../components/StateViews";
import { useWorkbench } from "../context/WorkbenchContext";
import { formatDurationSeconds, formatNumber, toUtcIsoOrUndefined } from "../utils/format";

export const HistoricalAnalyticsView: React.FC = () => {
  const {
    client,
    selectedStation,
    selectedSensor,
    setActiveSection,
    displayTimezone,
    setDisplayTimezone,
    sourceMode,
    queryWindow,
  } = useWorkbench();

  const [granularity, setGranularity] = useState<AnalyticsGranularity>("daily");
  const [report, setReport] = useState<HistoricalAnalyticsReport | null>(null);
  const [provenance, setProvenance] = useState<ProvenanceMetadata | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<ApiClientError | null>(null);

  const loadAnalytics = useCallback(
    (signal?: AbortSignal) => {
      if (!selectedSensor) return;
      setLoading(true);
      setError(null);
      const isSubDaily = queryWindow.data === "measurements" || queryWindow.data === "hours";
      client
        .getAnalytics(
          selectedSensor.id,
          {
            source: sourceMode,
            data: queryWindow.data,
            granularity,
            display_timezone: displayTimezone,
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
              : new ApiClientError(err instanceof Error ? err.message : "Analytics query failed.")
          );
          setLoading(false);
        });
    },
    [client, selectedSensor, sourceMode, queryWindow, granularity, displayTimezone]
  );

  useEffect(() => {
    const controller = new AbortController();
    loadAnalytics(controller.signal);
    return () => controller.abort();
  }, [loadAnalytics]);

  if (!selectedStation || !selectedSensor) {
    return (
      <EmptyState
        title="Select a Sensor for Historical Analytics"
        description="Choose a monitoring station and sensor channel in Explore Stations to compute hourly, daily, and monthly aggregations, distribution quantiles, and trend diagnostics."
        actionLabel="Explore Stations"
        onAction={() => setActiveSection("explore")}
      />
    );
  }

  return (
    <div className="space-y-6">
      <section className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-borderline bg-panel p-4">
        <div className="flex flex-wrap gap-2">
          {(["hourly", "daily", "monthly"] as const).map((g) => (
            <button
              key={g}
              type="button"
              onClick={() => setGranularity(g)}
              className={`rounded-md border px-3 py-1.5 text-xs font-semibold capitalize transition focus:outline-none focus:ring-2 focus:ring-cyanlab ${
                granularity === g
                  ? "border-cyanlab bg-cyanlab/15 text-cyanlab"
                  : "border-borderline bg-surface text-muted hover:text-ink"
              }`}
            >
              {g} View
            </button>
          ))}
        </div>

        <div className="flex items-center gap-2 text-xs">
          <select
            aria-label="Analytics display timezone"
            value={displayTimezone}
            onChange={(e) => setDisplayTimezone(e.target.value as "UTC" | "Asia/Kolkata")}
            className="rounded border border-borderline bg-surface px-2.5 py-1.5 font-mono text-ink"
          >
            <option value="Asia/Kolkata">IST (Asia/Kolkata)</option>
            <option value="UTC">UTC</option>
          </select>
          <button
            type="button"
            onClick={() =>
              client.downloadSensorCsv(selectedSensor.id, {
                dataset: "analytics",
                source: sourceMode,
                data: queryWindow.data,
                granularity,
                display_timezone: displayTimezone,
              })
            }
            className="inline-flex items-center gap-1.5 rounded-md border border-borderline bg-surface px-3 py-1.5 font-medium text-ink hover:border-cyanlab"
          >
            <Download className="h-3.5 w-3.5 text-cyanlab" aria-hidden="true" />
            Export CSV
          </button>
          <button
            type="button"
            onClick={() => loadAnalytics()}
            className="rounded-md border border-cyanlab/40 bg-cyanlab/10 px-3 py-1.5 font-semibold text-cyanlab hover:bg-cyanlab/20"
          >
            Refresh
          </button>
        </div>
      </section>

      {error && (
        <ErrorBanner
          title="Historical Analytics Error"
          message={error.message}
          errorCode={error.errorCode}
          onRetry={() => loadAnalytics()}
        />
      )}

      {loading && <LoadingSkeleton rows={5} label="Computing historical aggregations..." />}

      {!loading && report && (
        <>
          <section className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <MetricCard
              label="Mean / Median"
              value={`${formatNumber(report.distribution.mean)} / ${formatNumber(report.distribution.median)}`}
              unit={report.unit ?? undefined}
              accent="cyan"
              subtitle={`SD: ${formatNumber(report.distribution.std)} · n=${report.distribution.count}`}
            />
            <MetricCard
              label="Trend Slope (OLS)"
              value={
                report.trend.slope_per_day !== null
                  ? `${report.trend.slope_per_day > 0 ? "+" : ""}${formatNumber(report.trend.slope_per_day, 3)}`
                  : "Insufficient"
              }
              unit={report.trend.slope_per_day !== null ? `${report.unit ?? ""}/day` : undefined}
              accent="neutral"
              subtitle={
                report.trend.r_squared !== null
                  ? `Direction: ${report.trend.direction} · R²=${formatNumber(report.trend.r_squared, 3)}`
                  : report.trend.note
              }
            />
            <MetricCard
              label="Period Comparison"
              value={
                report.period_comparison.absolute_delta !== null
                  ? `${report.period_comparison.absolute_delta > 0 ? "+" : ""}${formatNumber(report.period_comparison.absolute_delta, 2)}`
                  : "Insufficient"
              }
              unit={report.period_comparison.absolute_delta !== null ? report.unit ?? undefined : undefined}
              accent="neutral"
              subtitle={
                report.period_comparison.percent_change !== null
                  ? `${report.period_comparison.percent_change > 0 ? "+" : ""}${report.period_comparison.percent_change}% (2nd half vs 1st)`
                  : report.period_comparison.note
              }
            />
            <MetricCard
              label="Coverage & Freshness"
              value={`${formatNumber(report.coverage_percentage, 1)}%`}
              accent={report.is_stale ? "amber" : "green"}
              subtitle={`Freshness: ${formatDurationSeconds(report.freshness_seconds)} (${report.is_stale ? "Stale" : "Current"})`}
            />
          </section>

          <section className="rounded-lg border border-borderline bg-panel p-5">
            <h3 className="mb-4 text-sm font-semibold text-ink">
              {granularity.charAt(0).toUpperCase() + granularity.slice(1)} Mean, Min & Max (
              {report.unit ?? selectedSensor.units} · {report.display_timezone})
            </h3>
            {report.series.length === 0 ? (
              <p className="py-8 text-center text-sm text-muted">
                No time buckets available for this granularity.
              </p>
            ) : (
              <div className="h-72 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={report.series}>
                    <CartesianGrid strokeDasharray="3 3" stroke="rgba(148,163,184,0.18)" />
                    <XAxis dataKey="bucket_label" tick={{ fontSize: 11, fill: "#94a3b8" }} />
                    <YAxis tick={{ fontSize: 11, fill: "#94a3b8" }} />
                    <Tooltip
                      contentStyle={{
                        backgroundColor: "#090b0e",
                        borderColor: "#252b36",
                        fontSize: "12px",
                      }}
                    />
                    <Legend wrapperStyle={{ fontSize: "12px" }} />
                    <Line
                      type="monotone"
                      dataKey="mean"
                      name={`Mean (${report.unit ?? ""})`}
                      stroke="#22d3ee"
                      strokeWidth={2}
                      dot={{ r: 2 }}
                      connectNulls={false}
                    />
                    <Line
                      type="monotone"
                      dataKey="max"
                      name="Max"
                      stroke="#f59e0b"
                      strokeWidth={1.5}
                      strokeDasharray="4 4"
                      dot={false}
                      connectNulls={false}
                    />
                    <Line
                      type="monotone"
                      dataKey="min"
                      name="Min"
                      stroke="#34d399"
                      strokeWidth={1.5}
                      strokeDasharray="4 4"
                      dot={false}
                      connectNulls={false}
                    />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            )}
          </section>

          {/* Percentile & Period Comparison Summary */}
          <div className="grid gap-6 lg:grid-cols-2">
            <section className="rounded-lg border border-borderline bg-panel p-5">
              <h3 className="mb-3 text-sm font-semibold text-ink">
                Distribution Percentiles ({report.unit ?? selectedSensor.units})
              </h3>
              <dl className="grid grid-cols-3 gap-2.5 text-xs">
                {[
                  ["Min", report.distribution.min],
                  ["P10", report.distribution.p10],
                  ["P25", report.distribution.p25],
                  ["Median (P50)", report.distribution.median],
                  ["P75", report.distribution.p75],
                  ["P90", report.distribution.p90],
                  ["P95", report.distribution.p95],
                  ["Max", report.distribution.max],
                  ["Valid Zeros", report.distribution.valid_zero_count],
                ].map(([lbl, val]) => (
                  <div key={String(lbl)} className="rounded bg-surface p-2.5">
                    <dt className="text-muted">{lbl}</dt>
                    <dd className="mt-1 font-mono font-semibold text-ink">
                      {typeof val === "number" ? formatNumber(val, lbl === "Valid Zeros" ? 0 : 2) : "—"}
                    </dd>
                  </div>
                ))}
              </dl>
            </section>

            <section className="rounded-lg border border-borderline bg-panel p-5 text-xs">
              <h3 className="mb-3 text-sm font-semibold text-ink">Period-over-Period Breakdown</h3>
              {report.period_comparison.status === "insufficient_data" ? (
                <p className="text-muted">{report.period_comparison.note}</p>
              ) : (
                <dl className="space-y-2.5">
                  <div className="flex justify-between rounded bg-surface p-2.5">
                    <dt className="text-muted">
                      Baseline ({report.period_comparison.baseline_label})
                    </dt>
                    <dd className="font-mono text-ink">
                      {formatNumber(report.period_comparison.baseline_mean)} {report.unit} (n=
                      {report.period_comparison.baseline_count})
                    </dd>
                  </div>
                  <div className="flex justify-between rounded bg-surface p-2.5">
                    <dt className="text-muted">Recent ({report.period_comparison.recent_label})</dt>
                    <dd className="font-mono text-ink">
                      {formatNumber(report.period_comparison.recent_mean)} {report.unit} (n=
                      {report.period_comparison.recent_count})
                    </dd>
                  </div>
                  <p className="text-muted">{report.period_comparison.note}</p>
                </dl>
              )}
            </section>
          </div>
        </>
      )}

      <ProvenancePanel provenance={provenance} timezone={displayTimezone} />
    </div>
  );
};
