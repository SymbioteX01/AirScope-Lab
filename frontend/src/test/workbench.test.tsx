import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import App from "../App";
import { AirScopeApiClient, ApiClientError } from "../api/client";
import type {
  AnomalyDetectionReport,
  HealthStatus,
  HistoricalAnalyticsReport,
  NormalizedLatestReading,
  NormalizedLocation,
  NormalizedMeasurement,
  NormalizedSensorSummary,
  ProvenanceMetadata,
  QualityAuditReport,
  SensorWorkbenchSummary,
} from "../api/types";

const SAMPLE_PROVENANCE: ProvenanceMetadata = {
  source_platform: "OpenAQ API v3",
  sdk_name: "openaq-python",
  sdk_version: "1.2.0",
  retrieved_at_utc: "2026-11-01T12:00:00Z",
  endpoint: "/v3/locations",
  query_params: { preset: "pune" },
  cache_hit: false,
  pages_fetched: 1,
  rate_limit: { configured_max_per_minute: 50, upstream_limit: 60, upstream_remaining: 57 },
  non_affiliation_notice: "Independent research workbench; not affiliated with OpenAQ.",
  attribution_notice: "Data via OpenAQ API v3.",
  licenses: [
    {
      id: 33,
      name: "CC BY 4.0",
      commercial_use_allowed: true,
      attribution_required: true,
      share_alike_required: false,
      modification_allowed: true,
      redistribution_allowed: true,
      source_url: "https://creativecommons.org/licenses/by/4.0/",
    },
  ],
};

const SAMPLE_SENSOR: NormalizedSensorSummary = {
  id: 501,
  name: "pm25 µg/m³",
  parameter_id: 2,
  parameter_name: "pm25",
  parameter_display_name: "PM2.5",
  units: "µg/m³",
  datetime_first_utc: "2024-01-01T00:00:00Z",
  datetime_last_utc: "2026-11-01T11:00:00Z",
  coverage: null,
  latest_value: 34.5,
  latest_datetime_utc: "2026-11-01T11:00:00Z",
  summary: null,
};

const SAMPLE_LOCATION: NormalizedLocation = {
  id: 8118,
  name: "Karve Road, Pune - MPCB",
  locality: "Pune",
  timezone: "Asia/Kolkata",
  country: { id: 9, code: "IN", name: "India" },
  owner: { id: 1, name: "MPCB" },
  provider: { id: 2, name: "CPCB" },
  is_mobile: false,
  is_monitor: true,
  instruments: [{ id: 7, name: "BAM-1020" }],
  sensors: [SAMPLE_SENSOR],
  coordinates: { latitude: 18.5089, longitude: 73.8165 },
  bounds: [73.8, 18.5, 73.9, 18.6],
  distance_meters: 4200,
  datetime_first_utc: "2024-01-01T00:00:00Z",
  datetime_last_utc: "2026-11-01T11:00:00Z",
  freshness_seconds: 3600,
  license_ids: [33],
};

const SAMPLE_MEASUREMENTS: NormalizedMeasurement[] = [
  {
    period_label: "1hour",
    interval: "01:00:00",
    datetime_from_utc: "2026-11-01T10:00:00Z",
    datetime_to_utc: "2026-11-01T11:00:00Z",
    datetime_from_local: "2026-11-01T15:30:00+05:30",
    datetime_to_local: "2026-11-01T16:30:00+05:30",
    parameter_id: 2,
    parameter_name: "pm25",
    parameter_display_name: "PM2.5",
    raw_value: 0.0,
    raw_unit: "µg/m³",
    normalized_value: 0.0,
    normalized_unit: "µg/m³",
    unit_conversion_note: null,
    is_missing: false,
    is_zero: true,
    quality_flags: [],
    coverage: null,
    summary: null,
  },
  {
    period_label: "1hour",
    interval: "01:00:00",
    datetime_from_utc: "2026-11-01T09:00:00Z",
    datetime_to_utc: "2026-11-01T10:00:00Z",
    datetime_from_local: "2026-11-01T14:30:00+05:30",
    datetime_to_local: "2026-11-01T15:30:00+05:30",
    parameter_id: 2,
    parameter_name: "pm25",
    parameter_display_name: "PM2.5",
    raw_value: 41.2,
    raw_unit: "µg/m³",
    normalized_value: 41.2,
    normalized_unit: "µg/m³",
    unit_conversion_note: null,
    is_missing: false,
    is_zero: false,
    quality_flags: [],
    coverage: null,
    summary: null,
  },
];

const SAMPLE_QUALITY: QualityAuditReport = {
  sensor_id: 501,
  parameter_name: "pm25",
  overall_score: 92.4,
  quality_grade: "excellent",
  score_formula_note: "Weighted quality score = 0.35*completeness + ...",
  metric_scores: [
    {
      name: "completeness",
      score: 95,
      weight: 0.35,
      weighted_contribution: 33.25,
      explanation: "19 valid observations including 1 valid zero.",
    },
  ],
  counts: {
    total_records_received: 20,
    valid_records_count: 19,
    valid_zero_count: 1,
    missing_value_records_count: 1,
    missing_expected_buckets_count: 1,
    effective_expected_count: 20,
    missing_value_percentage: 5.0,
    duplicate_exact_count: 0,
    duplicate_conflicting_count: 0,
    invalid_timestamp_count: 0,
    negative_value_count: 0,
    suspicious_extreme_count: 0,
    inconsistent_unit_count: 0,
    flatline_zero_runs_count: 0,
  },
  temporal_coverage: {
    observed_first_utc: "2026-11-01T00:00:00Z",
    observed_last_utc: "2026-11-01T11:00:00Z",
    expected_interval_seconds: 3600,
    interval_source: "inferred_median",
    observed_interval_median_seconds: 3600,
    observed_interval_p10_seconds: 3600,
    observed_interval_p90_seconds: 3600,
    temporal_coverage_percentage: 95.0,
    freshness_seconds: 3600,
    is_stale: false,
  },
  units_observed: ["µg/m³"],
  normalized_units_observed: ["µg/m³"],
  total_gaps_count: 1,
  gaps: [
    {
      start_utc: "2026-11-01T04:00:00Z",
      end_utc: "2026-11-01T06:00:00Z",
      duration_seconds: 7200,
      missing_intervals_estimated: 1,
    },
  ],
  issues: [
    {
      code: "valid_zeros_preserved",
      severity: "info",
      count: 1,
      message: "Preserved 1 explicit 0.0 measurement(s) as valid readings.",
      sample_timestamps_utc: [],
    },
  ],
  record_flags_summary: {},
};

const SAMPLE_ANOMALIES: AnomalyDetectionReport = {
  sensor_id: 501,
  parameter_name: "pm25",
  total_records_received: 20,
  valid_samples_evaluated: 19,
  skipped_missing_or_invalid_count: 1,
  display_timezone: "Asia/Kolkata",
  disclaimer:
    "All flagged points are statistical deviations requiring contextual investigation.",
  method_summaries: [
    {
      method: "iqr",
      status: "completed",
      flagged_count: 1,
      threshold: 1.5,
      parameters: { q1: 20, q3: 45, iqr: 25 },
      note: "Evaluated 19 samples.",
    },
    {
      method: "rolling",
      status: "skipped_insufficient_samples",
      flagged_count: 0,
      threshold: 3.0,
      parameters: { min_samples: 24 },
      note: "Minimum sample threshold not met for rolling window.",
    },
  ],
  anomalies: [
    {
      timestamp_utc: "2026-11-01T09:00:00Z",
      timestamp_display: "2026-11-01T14:30:00+05:30",
      display_timezone: "Asia/Kolkata",
      original_value: 295.0,
      raw_unit: "µg/m³",
      normalized_value: 295.0,
      normalized_unit: "µg/m³",
      method: "iqr",
      score: 4.1,
      threshold: 1.5,
      direction: "high",
      classification: "statistical_flag_requires_investigation",
      explanation: "Value 295 µg/m³ lies outside Tukey IQR fence.",
    },
  ],
};

const SAMPLE_ANALYTICS: HistoricalAnalyticsReport = {
  sensor_id: 501,
  parameter_name: "pm25",
  unit: "µg/m³",
  granularity: "daily",
  display_timezone: "Asia/Kolkata",
  observed_first_utc: "2026-11-01T00:00:00Z",
  observed_last_utc: "2026-11-01T11:00:00Z",
  observed_first_display: "2026-11-01T05:30:00+05:30",
  observed_last_display: "2026-11-01T16:30:00+05:30",
  freshness_seconds: 3600,
  is_stale: false,
  coverage_percentage: 95.0,
  distribution: {
    count: 19,
    missing_count: 1,
    valid_zero_count: 1,
    min: 0.0,
    max: 295.0,
    mean: 42.3,
    median: 31.0,
    std: 58.2,
    p10: 14.0,
    p25: 20.0,
    p75: 45.0,
    p90: 68.0,
    p95: 180.0,
  },
  series: [
    {
      bucket_start_utc: "2026-10-31T18:30:00Z",
      bucket_start_display: "2026-11-01T00:00:00+05:30",
      bucket_label: "2026-11-01",
      count: 19,
      missing_count: 1,
      valid_zero_count: 1,
      min: 0.0,
      max: 295.0,
      mean: 42.3,
      median: 31.0,
      std: 58.2,
    },
  ],
  trend: {
    direction: "increasing",
    slope_per_day: 2.5,
    r_squared: 0.72,
    buckets_evaluated: 3,
    note: "OLS slope across daily bucket means.",
  },
  period_comparison: {
    status: "completed",
    baseline_label: "2026-10-29 to 2026-10-30",
    recent_label: "2026-10-31 to 2026-11-01",
    baseline_count: 9,
    recent_count: 10,
    baseline_mean: 35.0,
    recent_mean: 48.8,
    absolute_delta: 13.8,
    percent_change: 39.43,
    note: "Chronological split comparison.",
  },
};

function makeMockClient(): AirScopeApiClient {
  const client = new AirScopeApiClient("http://localhost:8000");
  vi.spyOn(client, "getHealth").mockResolvedValue({
    status: "ok",
    meta: null,
    provenance: null,
    data: {
      service: "airscope-lab-backend",
      version: "0.3.0",
      environment: "test",
      timestamp_utc: "2026-11-01T12:00:00Z",
      openaq_sdk_version: "1.2.0",
      openaq_configured: true,
      openaq_key_format_valid: true,
      database_backend: "sqlite",
      database_migrations_applied: 1,
      cache: { enabled: true, ttl_seconds: 900, memory_entries: 1, disk_enabled: false },
      rate_limit: { configured_max_per_minute: 50, upstream_limit: 60, upstream_remaining: 57 },
    } satisfies HealthStatus,
  });
  vi.spyOn(client, "listLocations").mockResolvedValue({
    status: "ok",
    data: [SAMPLE_LOCATION],
    meta: { page: 1, limit: 25, found: 1, returned: 1, pages_fetched: 1, truncated: false },
    provenance: SAMPLE_PROVENANCE,
  });
  vi.spyOn(client, "getSensor").mockResolvedValue({
    status: "ok",
    data: SAMPLE_SENSOR,
    meta: null,
    provenance: SAMPLE_PROVENANCE,
  });
  vi.spyOn(client, "getLocationLatest").mockResolvedValue({
    status: "ok",
    data: [
      {
        locations_id: 8118,
        sensors_id: 501,
        datetime_utc: "2026-11-01T11:00:00Z",
        datetime_local: "2026-11-01T16:30:00+05:30",
        value: 0.0,
        is_missing: false,
        is_zero: true,
        coordinates: { latitude: 18.5089, longitude: 73.8165 },
      },
    ] satisfies NormalizedLatestReading[],
    meta: null,
    provenance: SAMPLE_PROVENANCE,
  });
  vi.spyOn(client, "listMeasurements").mockResolvedValue({
    status: "ok",
    data: SAMPLE_MEASUREMENTS,
    meta: { page: 1, limit: 200, found: 2, returned: 2, pages_fetched: 1, truncated: false },
    provenance: SAMPLE_PROVENANCE,
  });
  vi.spyOn(client, "runCustomQualityAudit").mockResolvedValue({
    status: "ok",
    data: SAMPLE_QUALITY,
    meta: null,
    provenance: SAMPLE_PROVENANCE,
  });
  vi.spyOn(client, "getAnomalies").mockResolvedValue({
    status: "ok",
    data: SAMPLE_ANOMALIES,
    meta: null,
    provenance: SAMPLE_PROVENANCE,
  });
  vi.spyOn(client, "getAnalytics").mockResolvedValue({
    status: "ok",
    data: SAMPLE_ANALYTICS,
    meta: null,
    provenance: SAMPLE_PROVENANCE,
  });
  vi.spyOn(client, "getWorkbenchSummary").mockResolvedValue({
    status: "ok",
    data: {
      sensor_id: 501,
      data_source_used: "stored",
      records_evaluated: 20,
      latest_ingestion_run: null,
      quality: SAMPLE_QUALITY,
      anomalies: SAMPLE_ANOMALIES,
      analytics: SAMPLE_ANALYTICS,
      time_series_preview: SAMPLE_MEASUREMENTS,
    } satisfies SensorWorkbenchSummary,
    meta: null,
    provenance: SAMPLE_PROVENANCE,
  });
  return client;
}

describe("AirScope Lab Workbench", () => {
  it("shows backend unavailable error with retry when backend is unreachable", async () => {
    const client = new AirScopeApiClient("http://localhost:8000");
    vi.spyOn(client, "getHealth").mockRejectedValue(
      new ApiClientError("Unable to reach AirScope backend.", {
        errorCode: "backend_unreachable",
        isNetworkError: true,
      })
    );

    render(<App client={client} />);
    expect(await screen.findByText("Backend Unavailable")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /retry/i })).toBeInTheDocument();
  });

  it("supports station discovery, sensor workbench, quality, anomalies, analytics, and theme toggle", async () => {
    const user = userEvent.setup();
    const client = makeMockClient();

    render(<App client={client} />);

    // Overview loads backend connected badge and Pune stations
    expect(await screen.findByText("API Connected")).toBeInTheDocument();
    expect(await screen.findByText("Karve Road, Pune - MPCB")).toBeInTheDocument();

    // Toggle light/dark theme
    const themeBtn = screen.getByRole("button", { name: /switch to light theme/i });
    await user.click(themeBtn);
    expect(document.documentElement.classList.contains("dark")).toBe(false);

    // Navigate to Explore Stations, select station row, and open Sensor Workbench
    const primaryNav = screen.getByRole("navigation", { name: "Primary workbench navigation" });
    await user.click(within(primaryNav).getByRole("button", { name: "Explore Stations" }));
    await screen.findByRole("button", { name: "Pune (25km)" });
    const stationMatches = await screen.findAllByText("Karve Road, Pune - MPCB");
    await user.click(stationMatches[0]);
    expect(await screen.findByText("18.5089, 73.8165")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Open Workbench" }));

    // Sensor Workbench shows valid zero reading + provenance
    expect(await screen.findByText("Valid Zero")).toBeInTheDocument();
    expect(screen.getByText(/CC BY 4.0/)).toBeInTheDocument();

    // Switch granularity to days
    await user.selectOptions(screen.getByLabelText("Measurement granularity"), "days");
    await waitFor(() => {
      expect(client.listMeasurements).toHaveBeenCalledWith(
        501,
        expect.objectContaining({ data: "days" }),
        expect.any(AbortSignal)
      );
    });

    // Navigate to Data Quality
    await user.click(within(primaryNav).getByRole("button", { name: "Data Quality" }));
    expect(await screen.findByText("92.4")).toBeInTheDocument();
    expect(screen.getByText(/Grade: EXCELLENT/)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: /explain scoring methodology/i }));
    expect(screen.getByText("Quality Scoring Formula")).toBeInTheDocument();

    // Navigate to Anomaly Analysis
    await user.click(within(primaryNav).getByRole("button", { name: "Anomaly Analysis" }));
    expect(
      await screen.findByText(
        /Statistical flags require investigation\. These results do not confirm sensor failure or indicate medical risk\./i
      )
    ).toBeInTheDocument();
    expect(screen.getByText("295 µg/m³")).toBeInTheDocument();
    expect(screen.getByText(/skipped insufficient samples/i)).toBeInTheDocument();

    // Navigate to Historical Analytics and switch granularity
    await user.click(within(primaryNav).getByRole("button", { name: "Historical Analytics" }));
    expect(await screen.findByText(/42\.30 \/ 31\.00/)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "monthly View" }));
    await waitFor(() => {
      expect(client.getAnalytics).toHaveBeenCalledWith(
        501,
        expect.objectContaining({ granularity: "monthly" }),
        expect.any(AbortSignal)
      );
    });

    // Mobile drawer toggle check
    await user.click(screen.getByRole("button", { name: "Open navigation menu" }));
    expect(await screen.findByLabelText("Mobile navigation drawer")).toBeInTheDocument();
  });
});
