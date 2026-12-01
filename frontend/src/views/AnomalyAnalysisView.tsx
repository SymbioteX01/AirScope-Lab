import React, { useCallback, useEffect, useState } from "react";
import { AlertCircle, Download } from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { ApiClientError, isAbortError } from "../api/client";
import type { AnomalyDetectionReport, AnomalyMethod, ProvenanceMetadata } from "../api/types";
import { MetricCard } from "../components/MetricCard";
import { ProvenancePanel } from "../components/ProvenancePanel";
import { EmptyState, ErrorBanner, LoadingSkeleton } from "../components/StateViews";
import { useWorkbench } from "../context/WorkbenchContext";
import { formatNumber, formatTimestamp, toUtcIsoOrUndefined } from "../utils/format";

const ALL_METHODS: { id: AnomalyMethod; label: string }[] = [
  { id: "iqr", label: "IQR (Tukey)" },
  { id: "zscore", label: "Z-Score" },
  { id: "modified_zscore", label: "Modified Z-Score (MAD)" },
  { id: "rolling", label: "Rolling Deviation" },
];

export const AnomalyAnalysisView: React.FC = () => {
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

  const [methods, setMethods] = useState<AnomalyMethod[]>([
    "iqr",
    "zscore",
    "modified_zscore",
    "rolling",
  ]);
  const [minSamples, setMinSamples] = useState(10);
  const [iqrMultiplier, setIqrMultiplier] = useState(1.5);
  const [zThreshold, setZThreshold] = useState(3.0);
  const [modZThreshold, setModZThreshold] = useState(3.5);
  const [rollingWindow, setRollingWindow] = useState(24);

  const [report, setReport] = useState<AnomalyDetectionReport | null>(null);
  const [provenance, setProvenance] = useState<ProvenanceMetadata | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<ApiClientError | null>(null);

  const toggleMethod = (id: AnomalyMethod) => {
    setMethods((prev) => {
      if (prev.includes(id)) {
        return prev.length > 1 ? prev.filter((m) => m !== id) : prev;
      }
      return [...prev, id];
    });
  };

  const runDetection = useCallback(
    (signal?: AbortSignal) => {
      if (!selectedSensor) return;
      setLoading(true);
      setError(null);
      const isSubDaily = queryWindow.data === "measurements" || queryWindow.data === "hours";
      client
        .getAnomalies(
          selectedSensor.id,
          {
            source: sourceMode,
            data: queryWindow.data,
            methods,
            min_samples: minSamples,
            iqr_multiplier: iqrMultiplier,
            zscore_threshold: zThreshold,
            modified_zscore_threshold: modZThreshold,
            rolling_window: rollingWindow,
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
              : new ApiClientError(err instanceof Error ? err.message : "Anomaly detection failed.")
          );
          setLoading(false);
        });
    },
    [
      client,
      selectedSensor,
      sourceMode,
      queryWindow,
      methods,
      minSamples,
      iqrMultiplier,
      zThreshold,
      modZThreshold,
      rollingWindow,
      displayTimezone,
    ]
  );

  useEffect(() => {
    const controller = new AbortController();
    runDetection(controller.signal);
    return () => controller.abort();
  }, [runDetection]);

  if (!selectedStation || !selectedSensor) {
    return (
      <EmptyState
        title="Select a Sensor for Statistical Anomaly Screening"
        description="Choose a monitoring station and sensor channel in Explore Stations to screen for IQR, Z-score, MAD, and rolling-window statistical deviations."
        actionLabel="Explore Stations"
        onAction={() => setActiveSection("explore")}
      />
    );
  }

  return (
    <div className="space-y-6">
      {/* Mandatory Scientific Disclaimer */}
      <div
        role="note"
        className="flex items-start gap-3 rounded-lg border border-amber-500/40 bg-amber-500/10 p-4 text-xs text-ink"
      >
        <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-amber-400" aria-hidden="true" />
        <div>
          <span className="font-semibold">
            Statistical flags require investigation. These results do not confirm sensor failure or
            indicate medical risk.
          </span>
          {report && <p className="mt-1 text-muted">{report.disclaimer}</p>}
        </div>
      </div>

      {/* Method & Threshold Controls */}
      <section className="rounded-lg border border-borderline bg-panel p-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex flex-wrap gap-2">
            {ALL_METHODS.map((m) => {
              const active = methods.includes(m.id);
              return (
                <button
                  key={m.id}
                  type="button"
                  onClick={() => toggleMethod(m.id)}
                  aria-pressed={active}
                  className={`rounded-md border px-3 py-1.5 text-xs font-semibold transition focus:outline-none focus:ring-2 focus:ring-cyanlab ${
                    active
                      ? "border-cyanlab bg-cyanlab/15 text-cyanlab"
                      : "border-borderline bg-surface text-muted hover:text-ink"
                  }`}
                >
                  {m.label}
                </button>
              );
            })}
          </div>

          <div className="flex items-center gap-2 text-xs">
            <select
              aria-label="Anomaly display timezone"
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
                  dataset: "anomalies",
                  source: sourceMode,
                  data: queryWindow.data,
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
              onClick={() => runDetection()}
              className="rounded-md border border-cyanlab/40 bg-cyanlab/10 px-3 py-1.5 font-semibold text-cyanlab hover:bg-cyanlab/20"
            >
              Run Screening
            </button>
          </div>
        </div>

        <div className="mt-4 grid gap-3 border-t border-borderline pt-4 text-xs sm:grid-cols-2 lg:grid-cols-5">
          <label className="flex flex-col gap-1 text-muted">
            <span>Min Samples</span>
            <input
              type="number"
              min={3}
              max={1000}
              value={minSamples}
              onChange={(e) => setMinSamples(Math.max(3, Number(e.target.value) || 10))}
              className="rounded border border-borderline bg-surface px-2 py-1 font-mono text-ink"
            />
          </label>
          <label className="flex flex-col gap-1 text-muted">
            <span>IQR Multiplier</span>
            <input
              type="number"
              min={0.5}
              max={10}
              step={0.1}
              value={iqrMultiplier}
              onChange={(e) => setIqrMultiplier(Number(e.target.value) || 1.5)}
              className="rounded border border-borderline bg-surface px-2 py-1 font-mono text-ink"
            />
          </label>
          <label className="flex flex-col gap-1 text-muted">
            <span>Z-Score Threshold</span>
            <input
              type="number"
              min={1}
              max={10}
              step={0.1}
              value={zThreshold}
              onChange={(e) => setZThreshold(Number(e.target.value) || 3.0)}
              className="rounded border border-borderline bg-surface px-2 py-1 font-mono text-ink"
            />
          </label>
          <label className="flex flex-col gap-1 text-muted">
            <span>Modified Z Threshold</span>
            <input
              type="number"
              min={1}
              max={15}
              step={0.1}
              value={modZThreshold}
              onChange={(e) => setModZThreshold(Number(e.target.value) || 3.5)}
              className="rounded border border-borderline bg-surface px-2 py-1 font-mono text-ink"
            />
          </label>
          <label className="flex flex-col gap-1 text-muted">
            <span>Rolling Window</span>
            <input
              type="number"
              min={3}
              max={720}
              value={rollingWindow}
              onChange={(e) => setRollingWindow(Math.max(3, Number(e.target.value) || 24))}
              className="rounded border border-borderline bg-surface px-2 py-1 font-mono text-ink"
            />
          </label>
        </div>
      </section>

      {error && (
        <ErrorBanner
          title="Anomaly Screening Error"
          message={error.message}
          errorCode={error.errorCode}
          onRetry={() => runDetection()}
        />
      )}

      {loading && <LoadingSkeleton rows={4} label="Running statistical anomaly screening..." />}

      {!loading && report && (
        <>
          <section className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <MetricCard
              label="Total Flags Emitted"
              value={report.anomalies.length}
              accent={report.anomalies.length > 0 ? "amber" : "green"}
              subtitle="Across selected screening methods"
            />
            <MetricCard
              label="Valid Samples Evaluated"
              value={report.valid_samples_evaluated}
              accent="cyan"
              subtitle={`Out of ${report.total_records_received} received`}
            />
            <MetricCard
              label="Skipped Missing / Invalid"
              value={report.skipped_missing_or_invalid_count}
              subtitle="Excluded before distribution math"
            />
            <MetricCard
              label="Display Timezone"
              value={report.display_timezone}
              subtitle="Timestamps normalized in UTC core"
            />
          </section>

          {/* Method Summaries */}
          <section className="grid gap-4 md:grid-cols-2 lg:grid-cols-4">
            {report.method_summaries.map((ms) => (
              <div key={ms.method} className="rounded-lg border border-borderline bg-panel p-4 text-xs">
                <div className="flex items-center justify-between">
                  <span className="font-mono font-semibold uppercase text-ink">{ms.method}</span>
                  <span
                    className={`rounded px-1.5 py-0.5 text-[10px] ${
                      ms.status === "completed"
                        ? "bg-greenlab/15 text-greenlab"
                        : "bg-amber-500/15 text-amber-400"
                    }`}
                  >
                    {ms.status.replace(/_/g, " ")}
                  </span>
                </div>
                <div className="mt-2 font-mono text-lg font-semibold text-cyanlab">
                  {ms.flagged_count} flagged
                </div>
                <p className="mt-1.5 text-muted">{ms.note}</p>
              </div>
            ))}
          </section>

          {/* Flagged Magnitude Chart */}
          {report.anomalies.length > 0 && (
            <section className="rounded-lg border border-borderline bg-panel p-5">
              <h3 className="mb-4 text-sm font-semibold text-ink">
                Flagged Observations by Method & Score
              </h3>
              <div className="h-64 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart
                    data={report.anomalies.slice(0, 60).map((a) => ({
                      label: `${a.method} (${formatTimestamp(a.timestamp_utc, displayTimezone)})`,
                      value: a.normalized_value,
                      score: a.score,
                    }))}
                  >
                    <CartesianGrid strokeDasharray="3 3" stroke="rgba(148,163,184,0.18)" />
                    <XAxis dataKey="label" hide />
                    <YAxis tick={{ fontSize: 11, fill: "#94a3b8" }} />
                    <Tooltip
                      contentStyle={{
                        backgroundColor: "#090b0e",
                        borderColor: "#252b36",
                        fontSize: "12px",
                      }}
                    />
                    <Bar dataKey="value" name="Normalized Value" fill="#f59e0b" />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </section>
          )}

          {/* Flagged Points Table */}
          <section className="overflow-hidden rounded-lg border border-borderline bg-panel">
            <div className="border-b border-borderline px-4 py-3 text-xs font-semibold uppercase tracking-wider text-muted">
              Statistical Flag Ledger ({report.anomalies.length})
            </div>
            {report.anomalies.length === 0 ? (
              <p className="p-4 text-xs text-muted">
                No statistical flags emitted under the active thresholds and sample size.
              </p>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className="border-b border-borderline bg-surface/60 text-[11px] uppercase text-muted">
                    <tr>
                      <th className="px-4 py-2.5">Timestamp ({report.display_timezone})</th>
                      <th className="px-4 py-2.5">Method</th>
                      <th className="px-4 py-2.5">Original Value</th>
                      <th className="px-4 py-2.5">Score / Threshold</th>
                      <th className="px-4 py-2.5">Direction</th>
                      <th className="px-4 py-2.5">Explanation</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-borderline">
                    {report.anomalies.map((flag, i) => (
                      <tr key={`${flag.timestamp_utc}-${flag.method}-${i}`}>
                        <td className="px-4 py-2.5 font-mono text-muted">
                          {formatTimestamp(flag.timestamp_utc, displayTimezone)}
                        </td>
                        <td className="px-4 py-2.5 font-mono text-cyanlab">{flag.method}</td>
                        <td className="px-4 py-2.5 font-mono text-ink">
                          {flag.original_value ?? flag.normalized_value} {flag.raw_unit}
                        </td>
                        <td className="px-4 py-2.5 font-mono text-amber-400">
                          {formatNumber(flag.score, 2)} / {formatNumber(flag.threshold, 2)}
                        </td>
                        <td className="px-4 py-2.5 font-mono uppercase text-ink">
                          {flag.direction}
                        </td>
                        <td className="max-w-md px-4 py-2.5 text-muted">{flag.explanation}</td>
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
