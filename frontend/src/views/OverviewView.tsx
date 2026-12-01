import React, { useCallback, useEffect, useState } from "react";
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
  NormalizedLatestReading,
  NormalizedLocation,
  SensorWorkbenchSummary,
} from "../api/types";
import { MetricCard } from "../components/MetricCard";
import { EmptyState, ErrorBanner, LoadingSkeleton } from "../components/StateViews";
import { useWorkbench } from "../context/WorkbenchContext";
import { formatDurationSeconds, formatNumber, formatTimestamp } from "../utils/format";

export const OverviewView: React.FC = () => {
  const {
    client,
    health,
    healthLoading,
    healthError,
    refreshHealth,
    selectedStation,
    selectedSensor,
    selectStation,
    setActiveSection,
    displayTimezone,
    sourceMode,
    queryWindow,
  } = useWorkbench();

  const [puneStations, setPuneStations] = useState<NormalizedLocation[]>([]);
  const [stationsLoading, setStationsLoading] = useState(false);
  const [stationsError, setStationsError] = useState<ApiClientError | null>(null);

  const [latestReadings, setLatestReadings] = useState<NormalizedLatestReading[]>([]);
  const [summary, setSummary] = useState<SensorWorkbenchSummary | null>(null);
  const [summaryLoading, setSummaryLoading] = useState(false);
  const [summaryError, setSummaryError] = useState<ApiClientError | null>(null);

  const loadStations = useCallback(
    (signal?: AbortSignal) => {
      if (!health?.openaq_configured) return;
      setStationsLoading(true);
      setStationsError(null);
      client
        .listLocations({ preset: "pune", limit: 10 }, signal)
        .then((res) => {
          setPuneStations(res.data);
          setStationsLoading(false);
        })
        .catch((err: unknown) => {
          if (isAbortError(err)) return;
          setStationsError(
            err instanceof ApiClientError
              ? err
              : new ApiClientError(err instanceof Error ? err.message : "Failed to load stations.")
          );
          setStationsLoading(false);
        });
    },
    [client, health?.openaq_configured]
  );

  useEffect(() => {
    const controller = new AbortController();
    loadStations(controller.signal);
    return () => controller.abort();
  }, [loadStations]);

  const loadSensorOverview = useCallback(
    (signal?: AbortSignal) => {
      if (!selectedStation || !selectedSensor) {
        setSummary(null);
        setLatestReadings([]);
        return;
      }
      setSummaryLoading(true);
      setSummaryError(null);

      Promise.allSettled([
        client.getLocationLatest(selectedStation.id, signal),
        client.getWorkbenchSummary(
          selectedSensor.id,
          {
            source: sourceMode,
            data: queryWindow.data,
            granularity: "daily",
            display_timezone: displayTimezone,
            limit: queryWindow.limit,
          },
          signal
        ),
      ]).then(([latestRes, sumRes]) => {
        if (signal?.aborted) return;
        if (latestRes.status === "fulfilled") {
          setLatestReadings(latestRes.value.data);
        } else {
          setLatestReadings([]);
        }
        if (sumRes.status === "fulfilled") {
          setSummary(sumRes.value.data);
        } else {
          const reason = sumRes.reason;
          if (!isAbortError(reason)) {
            setSummary(null);
            setSummaryError(
              reason instanceof ApiClientError
                ? reason
                : new ApiClientError(
                    reason instanceof Error ? reason.message : "Failed to load sensor overview."
                  )
            );
          }
        }
        setSummaryLoading(false);
      });
    },
    [client, selectedStation, selectedSensor, sourceMode, queryWindow.data, queryWindow.limit, displayTimezone]
  );

  useEffect(() => {
    const controller = new AbortController();
    loadSensorOverview(controller.signal);
    return () => controller.abort();
  }, [loadSensorOverview]);

  const activeLatest = latestReadings.find((r) => r.sensors_id === selectedSensor?.id);

  return (
    <div className="space-y-6">
      <section aria-label="Backend and API status">
        {healthError && (
          <ErrorBanner
            title="Backend Unavailable"
            message={healthError}
            errorCode="backend_unreachable"
            onRetry={refreshHealth}
          />
        )}
        {!healthError && !healthLoading && health && !health.openaq_configured && (
          <ErrorBanner
            title="OpenAQ API Key Not Configured on Server"
            message="The FastAPI backend is reachable, but OPENAQ_API_KEY is unset or using a placeholder in .env. Set a valid server-side key to query live stations."
            errorCode="configuration_error"
            onRetry={refreshHealth}
          />
        )}
      </section>

      {/* Live System Metrics */}
      <section className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <MetricCard
          label="Backend Service"
          value={health ? `v${health.version}` : healthLoading ? "Checking..." : "Offline"}
          accent={health ? "green" : "rose"}
          subtitle={
            health
              ? `Env: ${health.environment} · DB: ${health.database_backend} (${health.database_migrations_applied} migration)`
              : "Start uvicorn on port 8000"
          }
        />
        <MetricCard
          label="OpenAQ Upstream Quota"
          value={
            health?.rate_limit.upstream_remaining !== undefined &&
            health?.rate_limit.upstream_remaining !== null
              ? `${health.rate_limit.upstream_remaining}/${health.rate_limit.upstream_limit ?? 60}`
              : "Unavailable"
          }
          accent="cyan"
          subtitle={
            health
              ? `Client cap: ${health.rate_limit.configured_max_per_minute ?? 50} req/min · Cache TTL ${health.cache.ttl_seconds}s`
              : "Waiting for health check"
          }
        />
        <MetricCard
          label="Discovered Pune Stations"
          value={
            stationsLoading
              ? "Loading..."
              : health?.openaq_configured
                ? puneStations.length
                : "Unavailable"
          }
          accent="neutral"
          subtitle={
            health?.openaq_configured
              ? "Returned by /api/v1/locations?preset=pune (page 1)"
              : "Requires server OPENAQ_API_KEY"
          }
        />
        <MetricCard
          label="Selected Sensor Quality"
          value={
            summary
              ? `${formatNumber(summary.quality.overall_score, 1)} / 100`
              : selectedSensor
                ? summaryLoading
                  ? "Auditing..."
                  : "Unavailable"
                : "No Sensor"
          }
          accent={
            summary
              ? summary.quality.overall_score >= 75
                ? "green"
                : summary.quality.overall_score >= 50
                  ? "amber"
                  : "rose"
              : "neutral"
          }
          subtitle={
            summary
              ? `Grade: ${summary.quality.quality_grade} · ${summary.anomalies.anomalies.length} statistical flags`
              : "Select a station & sensor to inspect"
          }
        />
      </section>

      {/* Station & Sensor Summary or Prompt */}
      {!selectedStation || !selectedSensor ? (
        <div className="space-y-4">
          <EmptyState
            title="Select an Indian Monitoring Station to Begin"
            description="AirScope Lab audits actual OpenAQ v3 station availability, missingness, statistical flags, and historical trends without fabricating data. Start with Pune, Maharashtra, or India discovery."
            actionLabel="Explore Stations"
            onAction={() => setActiveSection("explore")}
          />

          {stationsError && (
            <ErrorBanner
              message={stationsError.message}
              errorCode={stationsError.errorCode}
              onRetry={() => loadStations()}
            />
          )}

          {puneStations.length > 0 && (
            <div className="rounded-lg border border-borderline bg-panel p-5">
              <div className="mb-3 flex items-center justify-between">
                <h2 className="text-sm font-semibold text-ink">
                  Available Stations in Pune Preset ({puneStations.length})
                </h2>
                <button
                  type="button"
                  onClick={() => setActiveSection("explore")}
                  className="text-xs font-medium text-cyanlab hover:underline"
                >
                  Open full explorer
                </button>
              </div>
              <div className="grid gap-3 md:grid-cols-2">
                {puneStations.slice(0, 6).map((station) => (
                  <button
                    key={station.id}
                    type="button"
                    onClick={() => {
                      selectStation(station);
                      setActiveSection("workbench");
                    }}
                    className="flex flex-col items-start rounded-md border border-borderline bg-surface p-3.5 text-left transition hover:border-cyanlab focus:outline-none focus:ring-2 focus:ring-cyanlab"
                  >
                    <div className="flex w-full items-center justify-between gap-2">
                      <span className="truncate text-sm font-semibold text-ink">
                        {station.name}
                      </span>
                      <span className="shrink-0 font-mono text-[11px] text-cyanlab">
                        #{station.id}
                      </span>
                    </div>
                    <div className="mt-1 text-xs text-muted">
                      {station.provider?.name ?? "Unknown provider"} · {station.sensors.length}{" "}
                      sensor(s) · Last seen: {formatTimestamp(station.datetime_last_utc, displayTimezone)}
                    </div>
                  </button>
                ))}
              </div>
            </div>
          )}
        </div>
      ) : (
        <div className="space-y-6">
          {summaryLoading && <LoadingSkeleton rows={4} label="Computing sensor overview..." />}
          {summaryError && (
            <ErrorBanner
              title="Unable to Load Sensor Summary"
              message={summaryError.message}
              errorCode={summaryError.errorCode}
              onRetry={() => loadSensorOverview()}
            />
          )}

          {summary && (
            <>
              <section className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
                <MetricCard
                  label={`Latest ${selectedSensor.parameter_display_name ?? selectedSensor.parameter_name}`}
                  value={
                    activeLatest
                      ? activeLatest.is_missing
                        ? "Missing"
                        : formatNumber(activeLatest.value, 2)
                      : selectedSensor.latest_value !== null
                        ? formatNumber(selectedSensor.latest_value, 2)
                        : "Unavailable"
                  }
                  unit={activeLatest?.is_missing ? undefined : selectedSensor.units}
                  accent={activeLatest?.is_zero ? "cyan" : "neutral"}
                  subtitle={
                    activeLatest
                      ? activeLatest.is_zero
                        ? "Valid 0.0 measurement (not missing)"
                        : formatTimestamp(activeLatest.datetime_utc, displayTimezone)
                      : `Freshness: ${formatDurationSeconds(selectedStation.freshness_seconds)}`
                  }
                />
                <MetricCard
                  label="Missing Coverage"
                  value={`${formatNumber(summary.quality.counts.missing_value_percentage, 1)}%`}
                  accent={summary.quality.counts.missing_value_percentage > 25 ? "amber" : "green"}
                  subtitle={`${summary.quality.counts.valid_records_count} valid · ${summary.quality.counts.valid_zero_count} valid zeros`}
                />
                <MetricCard
                  label="Statistical Flags"
                  value={summary.anomalies.anomalies.length}
                  accent={summary.anomalies.anomalies.length > 0 ? "amber" : "green"}
                  subtitle="Requires investigation (non-diagnostic)"
                />
                <MetricCard
                  label="Historical Trend"
                  value={summary.analytics.trend.direction.replace("_", " ")}
                  accent="cyan"
                  subtitle={
                    summary.analytics.trend.slope_per_day !== null
                      ? `Slope: ${summary.analytics.trend.slope_per_day} ${summary.analytics.unit ?? ""}/day`
                      : summary.analytics.trend.note
                  }
                />
              </section>

              <section className="rounded-lg border border-borderline bg-panel p-5">
                <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <h2 className="text-sm font-semibold text-ink">
                      Daily Trend Preview ({summary.analytics.unit ?? selectedSensor.units})
                    </h2>
                    <p className="text-xs text-muted">
                      Source: {summary.data_source_used} · {summary.records_evaluated} records
                      evaluated · Timezone: {displayTimezone}
                    </p>
                  </div>
                  <div className="flex gap-2">
                    <button
                      type="button"
                      onClick={() => setActiveSection("quality")}
                      className="rounded border border-borderline bg-surface px-2.5 py-1 text-xs font-medium text-ink hover:border-cyanlab"
                    >
                      Inspect Quality
                    </button>
                    <button
                      type="button"
                      onClick={() => setActiveSection("analytics")}
                      className="rounded border border-cyanlab/40 bg-cyanlab/10 px-2.5 py-1 text-xs font-medium text-cyanlab hover:bg-cyanlab/20"
                    >
                      Full Analytics
                    </button>
                  </div>
                </div>

                {summary.analytics.series.length === 0 ? (
                  <p className="py-8 text-center text-sm text-muted">
                    No aggregated buckets available for the current window.
                  </p>
                ) : (
                  <div className="h-64 w-full">
                    <ResponsiveContainer width="100%" height="100%">
                      <LineChart data={summary.analytics.series}>
                        <CartesianGrid strokeDasharray="3 3" stroke="rgba(148,163,184,0.18)" />
                        <XAxis dataKey="bucket_label" tick={{ fontSize: 11, fill: "#94a3b8" }} />
                        <YAxis
                          tick={{ fontSize: 11, fill: "#94a3b8" }}
                          label={{
                            value: summary.analytics.unit ?? selectedSensor.units,
                            angle: -90,
                            position: "insideLeft",
                            fill: "#94a3b8",
                            fontSize: 11,
                          }}
                        />
                        <Tooltip
                          contentStyle={{
                            backgroundColor: "#090b0e",
                            borderColor: "#252b36",
                            fontSize: "12px",
                          }}
                        />
                        <Line
                          type="monotone"
                          dataKey="mean"
                          name={`Mean (${summary.analytics.unit ?? selectedSensor.units})`}
                          stroke="#22d3ee"
                          strokeWidth={2}
                          dot={{ r: 3 }}
                          connectNulls={false}
                        />
                      </LineChart>
                    </ResponsiveContainer>
                  </div>
                )}
              </section>
            </>
          )}
        </div>
      )}
    </div>
  );
};
