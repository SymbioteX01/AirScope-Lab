import React, { useCallback, useEffect, useMemo, useState } from "react";
import { DatabaseZap, Download, DownloadCloud } from "lucide-react";
import {
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { ApiClientError, isAbortError } from "../api/client";
import type {
  DataSourceMode,
  IngestionRunSummary,
  MeasurementGranularity,
  NormalizedLatestReading,
  NormalizedMeasurement,
  NormalizedSensorSummary,
  ProvenanceMetadata,
} from "../api/types";
import { MetricCard } from "../components/MetricCard";
import { ProvenancePanel } from "../components/ProvenancePanel";
import { EmptyState, ErrorBanner, LoadingSkeleton } from "../components/StateViews";
import { useWorkbench } from "../context/WorkbenchContext";
import { formatDurationSeconds, formatNumber, formatTimestamp, toUtcIsoOrUndefined } from "../utils/format";

export const SensorWorkbenchView: React.FC = () => {
  const {
    client,
    selectedStation,
    selectedSensor,
    selectSensor,
    setActiveSection,
    displayTimezone,
    sourceMode,
    setSourceMode,
    queryWindow,
    setQueryWindow,
  } = useWorkbench();

  const [sensorDetail, setSensorDetail] = useState<NormalizedSensorSummary | null>(selectedSensor);
  const [latest, setLatest] = useState<NormalizedLatestReading | null>(null);
  const [measurements, setMeasurements] = useState<NormalizedMeasurement[]>([]);
  const [provenance, setProvenance] = useState<ProvenanceMetadata | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<ApiClientError | null>(null);

  const [ingesting, setIngesting] = useState(false);
  const [ingestResult, setIngestResult] = useState<IngestionRunSummary | null>(null);

  const buildWindowArgs = useCallback(() => {
    const isSubDaily = queryWindow.data === "measurements" || queryWindow.data === "hours";
    return {
      data: queryWindow.data,
      datetime_from: isSubDaily ? toUtcIsoOrUndefined(queryWindow.datetimeFrom) : undefined,
      datetime_to: isSubDaily ? toUtcIsoOrUndefined(queryWindow.datetimeTo) : undefined,
      date_from: !isSubDaily && queryWindow.dateFrom ? queryWindow.dateFrom : undefined,
      date_to: !isSubDaily && queryWindow.dateTo ? queryWindow.dateTo : undefined,
      limit: queryWindow.limit,
    };
  }, [queryWindow]);

  const loadSensorData = useCallback(
    (signal?: AbortSignal) => {
      if (!selectedStation || !selectedSensor) return;
      setLoading(true);
      setError(null);
      const winArgs = buildWindowArgs();

      Promise.allSettled([
        client.getSensor(selectedSensor.id, signal),
        client.getLocationLatest(selectedStation.id, signal),
        client.listMeasurements(selectedSensor.id, winArgs, signal),
      ]).then(([sensorRes, latestRes, measRes]) => {
        if (signal?.aborted) return;
        if (sensorRes.status === "fulfilled") {
          setSensorDetail(sensorRes.value.data);
        } else {
          setSensorDetail(selectedSensor);
        }
        if (latestRes.status === "fulfilled") {
          setLatest(latestRes.value.data.find((r) => r.sensors_id === selectedSensor.id) ?? null);
        } else {
          setLatest(null);
        }
        if (measRes.status === "fulfilled") {
          setMeasurements(measRes.value.data);
          setProvenance(measRes.value.provenance);
        } else {
          const reason = measRes.reason;
          if (!isAbortError(reason)) {
            setMeasurements([]);
            setError(
              reason instanceof ApiClientError
                ? reason
                : new ApiClientError(
                    reason instanceof Error ? reason.message : "Failed to fetch measurements."
                  )
            );
          }
        }
        setLoading(false);
      });
    },
    [client, selectedStation, selectedSensor, buildWindowArgs]
  );

  useEffect(() => {
    const controller = new AbortController();
    loadSensorData(controller.signal);
    return () => controller.abort();
  }, [loadSensorData]);

  const handleIngest = () => {
    if (!selectedSensor) return;
    setIngesting(true);
    setError(null);
    client
      .ingestSensor(selectedSensor.id, buildWindowArgs())
      .then((res) => {
        setIngestResult(res.data);
        if (res.provenance) setProvenance(res.provenance);
        setIngesting(false);
      })
      .catch((err: unknown) => {
        setError(
          err instanceof ApiClientError
            ? err
            : new ApiClientError(err instanceof Error ? err.message : "Ingestion failed.")
        );
        setIngesting(false);
      });
  };

  const chartData = useMemo(
    () =>
      [...measurements]
        .reverse()
        .map((m) => ({
          label: m.datetime_from_utc
            ? formatTimestamp(m.datetime_from_utc, displayTimezone)
            : "Invalid TS",
          value: m.is_missing ? null : m.normalized_value,
          isZero: m.is_zero,
          unit: m.normalized_unit,
        })),
    [measurements, displayTimezone]
  );

  if (!selectedStation || !selectedSensor) {
    return (
      <EmptyState
        title="No Sensor Selected"
        description="Choose a monitoring station and one of its pollutant channels in Explore Stations to load measurements, provenance, and quality audits."
        actionLabel="Explore Stations"
        onAction={() => setActiveSection("explore")}
      />
    );
  }

  const isSubDaily = queryWindow.data === "measurements" || queryWindow.data === "hours";

  return (
    <div className="space-y-6">
      {/* Station & Sensor Selector Strip */}
      <section className="rounded-lg border border-borderline bg-panel p-4">
        <div className="flex flex-col gap-4 lg:flex-row lg:items-center lg:justify-between">
          <div>
            <div className="text-xs font-semibold uppercase tracking-wider text-muted">
              {selectedStation.name} (#{selectedStation.id})
            </div>
            <h2 className="mt-0.5 text-lg font-semibold text-ink">
              {sensorDetail?.parameter_display_name ?? selectedSensor.parameter_name}{" "}
              <span className="font-mono text-sm text-cyanlab">({selectedSensor.units})</span>
            </h2>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <label className="text-xs text-muted">
              Sensor Channel:
              <select
                aria-label="Select sensor channel"
                value={selectedSensor.id}
                onChange={(e) => {
                  const next = selectedStation.sensors.find(
                    (s) => s.id === Number(e.target.value)
                  );
                  if (next) selectSensor(next);
                }}
                className="ml-2 rounded-md border border-borderline bg-surface px-2.5 py-1.5 text-xs text-ink focus:border-cyanlab focus:outline-none"
              >
                {selectedStation.sensors.map((s) => (
                  <option key={s.id} value={s.id}>
                    {s.parameter_display_name ?? s.parameter_name} ({s.units}) — #{s.id}
                  </option>
                ))}
              </select>
            </label>

            <button
              type="button"
              onClick={handleIngest}
              disabled={ingesting}
              className="inline-flex items-center gap-1.5 rounded-md border border-greenlab/40 bg-greenlab/10 px-3 py-1.5 text-xs font-semibold text-greenlab transition hover:bg-greenlab/20 disabled:opacity-50"
            >
              <DatabaseZap className="h-3.5 w-3.5" aria-hidden="true" />
              {ingesting ? "Persisting..." : "Ingest & Deduplicate"}
            </button>

            <button
              type="button"
              onClick={() =>
                client.downloadSensorCsv(selectedSensor.id, {
                  ...buildWindowArgs(),
                  dataset: "measurements",
                  source: sourceMode,
                  display_timezone: displayTimezone,
                })
              }
              className="inline-flex items-center gap-1.5 rounded-md border border-borderline bg-surface px-3 py-1.5 text-xs font-semibold text-ink transition hover:border-cyanlab"
            >
              <Download className="h-3.5 w-3.5 text-cyanlab" aria-hidden="true" />
              Export CSV
            </button>

            <button
              type="button"
              onClick={() => loadSensorData()}
              className="inline-flex items-center gap-1.5 rounded-md border border-cyanlab/40 bg-cyanlab/10 px-3 py-1.5 text-xs font-semibold text-cyanlab transition hover:bg-cyanlab/20"
            >
              <DownloadCloud className="h-3.5 w-3.5" aria-hidden="true" />
              Reload Window
            </button>
          </div>
        </div>

        {/* Granularity & Date Window Controls */}
        <div className="mt-4 flex flex-wrap items-end gap-3 border-t border-borderline pt-4 text-xs">
          <label className="flex flex-col gap-1 text-muted">
            <span>OpenAQ Data Route</span>
            <select
              aria-label="Measurement granularity"
              value={queryWindow.data}
              onChange={(e) =>
                setQueryWindow((prev) => ({
                  ...prev,
                  data: e.target.value as MeasurementGranularity,
                }))
              }
              className="rounded border border-borderline bg-surface px-2.5 py-1.5 text-ink focus:border-cyanlab focus:outline-none"
            >
              <option value="hours">Hourly (/hours)</option>
              <option value="days">Daily (/days)</option>
              <option value="measurements">Raw (/measurements)</option>
              <option value="years">Yearly (/years)</option>
            </select>
          </label>

          <label className="flex flex-col gap-1 text-muted">
            <span>Analysis Source</span>
            <select
              aria-label="Analysis source mode"
              value={sourceMode}
              onChange={(e) => setSourceMode(e.target.value as DataSourceMode)}
              className="rounded border border-borderline bg-surface px-2.5 py-1.5 text-ink focus:border-cyanlab focus:outline-none"
            >
              <option value="auto">Auto (Stored else Live)</option>
              <option value="stored">Stored DB Only</option>
              <option value="live">Live OpenAQ Fetch</option>
            </select>
          </label>

          {isSubDaily ? (
            <>
              <label className="flex flex-col gap-1 text-muted">
                <span>From (UTC/Local)</span>
                <input
                  type="datetime-local"
                  value={queryWindow.datetimeFrom}
                  onChange={(e) =>
                    setQueryWindow((prev) => ({ ...prev, datetimeFrom: e.target.value }))
                  }
                  className="rounded border border-borderline bg-surface px-2.5 py-1.5 font-mono text-ink"
                />
              </label>
              <label className="flex flex-col gap-1 text-muted">
                <span>To (UTC/Local)</span>
                <input
                  type="datetime-local"
                  value={queryWindow.datetimeTo}
                  onChange={(e) =>
                    setQueryWindow((prev) => ({ ...prev, datetimeTo: e.target.value }))
                  }
                  className="rounded border border-borderline bg-surface px-2.5 py-1.5 font-mono text-ink"
                />
              </label>
            </>
          ) : (
            <>
              <label className="flex flex-col gap-1 text-muted">
                <span>Date From</span>
                <input
                  type="date"
                  value={queryWindow.dateFrom}
                  onChange={(e) =>
                    setQueryWindow((prev) => ({ ...prev, dateFrom: e.target.value }))
                  }
                  className="rounded border border-borderline bg-surface px-2.5 py-1.5 font-mono text-ink"
                />
              </label>
              <label className="flex flex-col gap-1 text-muted">
                <span>Date To</span>
                <input
                  type="date"
                  value={queryWindow.dateTo}
                  onChange={(e) =>
                    setQueryWindow((prev) => ({ ...prev, dateTo: e.target.value }))
                  }
                  className="rounded border border-borderline bg-surface px-2.5 py-1.5 font-mono text-ink"
                />
              </label>
            </>
          )}

          <button
            type="button"
            onClick={() =>
              setQueryWindow((prev) => ({
                ...prev,
                datetimeFrom: "",
                datetimeTo: "",
                dateFrom: "",
                dateTo: "",
              }))
            }
            className="rounded border border-borderline bg-surface px-2.5 py-1.5 text-muted hover:text-ink"
          >
            Clear Bounds
          </button>
        </div>
      </section>

      {ingestResult && (
        <div className="rounded-lg border border-greenlab/40 bg-greenlab/10 px-4 py-3 text-xs text-ink">
          <strong className="text-greenlab">Persisted Run {ingestResult.run_id}:</strong> Received{" "}
          <span className="font-mono">{ingestResult.records_received}</span> · Inserted{" "}
          <span className="font-mono">{ingestResult.records_inserted}</span> · Deduplicated{" "}
          <span className="font-mono">{ingestResult.records_deduplicated}</span>.
        </div>
      )}

      {error && (
        <ErrorBanner
          title="Sensor Data Error"
          message={error.message}
          errorCode={error.errorCode}
          onRetry={() => loadSensorData()}
        />
      )}

      {/* Key Readouts */}
      <section className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <MetricCard
          label="Latest Reading"
          value={
            latest
              ? latest.is_missing
                ? "Missing"
                : formatNumber(latest.value, 2)
              : sensorDetail?.latest_value !== null && sensorDetail?.latest_value !== undefined
                ? formatNumber(sensorDetail.latest_value, 2)
                : "Unavailable"
          }
          unit={latest?.is_missing ? undefined : selectedSensor.units}
          subtitle={
            latest
              ? `${latest.is_zero ? "Valid zero · " : ""}${formatTimestamp(latest.datetime_utc, displayTimezone)}`
              : "Latest endpoint reading"
          }
        />
        <MetricCard
          label="Records Loaded"
          value={measurements.length}
          accent="cyan"
          subtitle={`Route: /${queryWindow.data} · Missing rows: ${measurements.filter((m) => m.is_missing).length}`}
        />
        <MetricCard
          label="Valid Zero Readings"
          value={measurements.filter((m) => m.is_zero && !m.is_missing).length}
          accent="green"
          subtitle="Explicit 0.0 measurements preserved"
        />
        <MetricCard
          label="Station Freshness"
          value={formatDurationSeconds(selectedStation.freshness_seconds)}
          subtitle={`Last updated: ${formatTimestamp(selectedStation.datetime_last_utc, displayTimezone)}`}
        />
      </section>

      {loading ? (
        <LoadingSkeleton rows={5} label="Loading sensor time series..." />
      ) : measurements.length === 0 ? (
        <EmptyState
          title="No Measurements Returned"
          description="OpenAQ returned 0 records for this sensor and date window. Try switching granularity between 'hours' and 'days' or clearing date bounds."
          actionLabel="Try Daily Route"
          onAction={() => setQueryWindow((p) => ({ ...p, data: "days" }))}
        />
      ) : (
        <>
          <section className="rounded-lg border border-borderline bg-panel p-5">
            <h3 className="mb-4 text-sm font-semibold text-ink">
              Normalized Measurement Time Series ({measurements[0]?.normalized_unit ?? selectedSensor.units})
            </h3>
            <div className="h-72 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={chartData}>
                  <CartesianGrid strokeDasharray="3 3" stroke="rgba(148,163,184,0.18)" />
                  <XAxis dataKey="label" tick={{ fontSize: 10, fill: "#94a3b8" }} minTickGap={24} />
                  <YAxis tick={{ fontSize: 11, fill: "#94a3b8" }} />
                  <Tooltip
                    contentStyle={{
                      backgroundColor: "#090b0e",
                      borderColor: "#252b36",
                      fontSize: "12px",
                    }}
                  />
                  <Line
                    type="monotone"
                    dataKey="value"
                    name={`Normalized (${measurements[0]?.normalized_unit ?? selectedSensor.units})`}
                    stroke="#22d3ee"
                    strokeWidth={2}
                    dot={false}
                    connectNulls={false}
                  />
                </LineChart>
              </ResponsiveContainer>
            </div>
          </section>

          <section className="overflow-hidden rounded-lg border border-borderline bg-panel">
            <div className="border-b border-borderline px-4 py-3 text-xs font-semibold uppercase tracking-wider text-muted">
              Measurement Audit Log (First {Math.min(50, measurements.length)} of {measurements.length})
            </div>
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-borderline bg-surface/60 text-[11px] uppercase text-muted">
                  <tr>
                    <th className="px-4 py-2.5">Timestamp ({displayTimezone})</th>
                    <th className="px-4 py-2.5">Raw Value</th>
                    <th className="px-4 py-2.5">Normalized Value</th>
                    <th className="px-4 py-2.5">State</th>
                    <th className="px-4 py-2.5">Flags</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-borderline">
                  {measurements.slice(0, 50).map((m, idx) => (
                    <tr key={`${m.datetime_from_utc ?? "na"}-${idx}`}>
                      <td className="px-4 py-2.5 font-mono text-muted">
                        {formatTimestamp(m.datetime_from_utc, displayTimezone)}
                      </td>
                      <td className="px-4 py-2.5 font-mono text-ink">
                        {m.raw_value !== null ? `${m.raw_value} ${m.raw_unit}` : "null"}
                      </td>
                      <td className="px-4 py-2.5 font-mono text-cyanlab">
                        {m.normalized_value !== null
                          ? `${formatNumber(m.normalized_value, 3)} ${m.normalized_unit}`
                          : "—"}
                      </td>
                      <td className="px-4 py-2.5">
                        {m.is_missing ? (
                          <span className="rounded bg-rose-500/15 px-1.5 py-0.5 text-[11px] text-rose-400">
                            Missing
                          </span>
                        ) : m.is_zero ? (
                          <span className="rounded bg-cyanlab/15 px-1.5 py-0.5 text-[11px] text-cyanlab">
                            Valid Zero
                          </span>
                        ) : (
                          <span className="rounded bg-greenlab/15 px-1.5 py-0.5 text-[11px] text-greenlab">
                            Valid
                          </span>
                        )}
                      </td>
                      <td className="px-4 py-2.5 text-muted">
                        {m.quality_flags.length > 0 ? m.quality_flags.join(", ") : "None"}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>
        </>
      )}

      <ProvenancePanel provenance={provenance} timezone={displayTimezone} />
    </div>
  );
};
