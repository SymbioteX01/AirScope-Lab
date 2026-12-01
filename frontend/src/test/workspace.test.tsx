import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import App from "../App";
import { AirScopeApiClient, ApiClientError } from "../api/client";
import type {
  AIExplanationResponse,
  HealthStatus,
  NormalizedLocation,
  NormalizedSensorSummary,
  ResearchRunRecord,
  RunComparisonResult,
  WorkspaceRecord,
} from "../api/types";

const SENSOR: NormalizedSensorSummary = {
  id: 501,
  name: "pm25 µg/m³",
  parameter_id: 2,
  parameter_name: "pm25",
  parameter_display_name: "PM2.5",
  units: "µg/m³",
  datetime_first_utc: "2024-01-01T00:00:00Z",
  datetime_last_utc: "2026-11-01T11:00:00Z",
  coverage: null,
  latest_value: 32.0,
  latest_datetime_utc: "2026-11-01T11:00:00Z",
  summary: null,
};

const STATION: NormalizedLocation = {
  id: 8118,
  name: "Shivajinagar, Pune - MPCB",
  locality: "Pune",
  timezone: "Asia/Kolkata",
  country: { id: 9, code: "IN", name: "India" },
  owner: { id: 1, name: "MPCB" },
  provider: { id: 2, name: "CPCB" },
  is_mobile: false,
  is_monitor: true,
  instruments: [],
  sensors: [SENSOR],
  coordinates: { latitude: 18.53, longitude: 73.84 },
  bounds: null,
  distance_meters: null,
  datetime_first_utc: "2024-01-01T00:00:00Z",
  datetime_last_utc: "2026-11-01T11:00:00Z",
  freshness_seconds: 3600,
  license_ids: [33],
};

const WORKSPACE: WorkspaceRecord = {
  id: "ws-11111111",
  name: "Pune PM2.5 Baseline",
  description: "Reproducible winter check",
  location_id: 8118,
  location_name: "Shivajinagar, Pune - MPCB",
  sensor_id: 501,
  parameter_name: "pm25",
  parameter_display_name: "PM2.5",
  units: "µg/m³",
  data_granularity: "hours",
  datetime_from_utc: null,
  datetime_to_utc: null,
  date_from: null,
  date_to: null,
  display_timezone: "Asia/Kolkata",
  source_mode: "auto",
  quality_config: {},
  anomaly_config: {},
  analytics_config: {},
  notes: null,
  created_at_utc: "2026-11-05T00:00:00Z",
  updated_at_utc: "2026-11-05T00:00:00Z",
};

function makeRun(id: string, tz: "Asia/Kolkata" | "UTC", score: number): ResearchRunRecord {
  return {
    id,
    workspace_id: WORKSPACE.id,
    workspace_name_snapshot: WORKSPACE.name,
    location_id: 8118,
    location_name: STATION.name,
    sensor_id: 501,
    parameter_name: "pm25",
    units: "µg/m³",
    data_granularity: "hours",
    datetime_from_utc: null,
    datetime_to_utc: null,
    date_from: null,
    date_to: null,
    display_timezone: tz,
    source_mode: "auto",
    data_source_used: "stored",
    ingestion_run_id: "ing-12345678",
    records_evaluated: 24,
    status: "success",
    error_message: null,
    quality_config: {},
    quality_result: {
      sensor_id: 501,
      parameter_name: "pm25",
      overall_score: score,
      quality_grade: "excellent",
      score_formula_note: "Weighted formula",
      metric_scores: [],
      counts: {
        total_records_received: 24,
        valid_records_count: 24,
        valid_zero_count: 2,
        missing_value_records_count: 0,
        missing_expected_buckets_count: 0,
        effective_expected_count: 24,
        missing_value_percentage: 0,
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
        observed_last_utc: "2026-11-01T23:00:00Z",
        expected_interval_seconds: 3600,
        interval_source: "inferred_median",
        observed_interval_median_seconds: 3600,
        observed_interval_p10_seconds: 3600,
        observed_interval_p90_seconds: 3600,
        temporal_coverage_percentage: 100,
        freshness_seconds: 3600,
        is_stale: false,
      },
      units_observed: ["µg/m³"],
      normalized_units_observed: ["µg/m³"],
      total_gaps_count: 0,
      gaps: [],
      issues: [],
      record_flags_summary: {},
    },
    anomaly_config: {},
    anomaly_result: {
      sensor_id: 501,
      parameter_name: "pm25",
      total_records_received: 24,
      valid_samples_evaluated: 24,
      skipped_missing_or_invalid_count: 0,
      display_timezone: tz,
      disclaimer: "Statistical flags require investigation.",
      method_summaries: [],
      anomalies: [],
    },
    analytics_config: {},
    analytics_result: {
      sensor_id: 501,
      parameter_name: "pm25",
      unit: "µg/m³",
      granularity: "daily",
      display_timezone: tz,
      observed_first_utc: "2026-11-01T00:00:00Z",
      observed_last_utc: "2026-11-01T23:00:00Z",
      observed_first_display: "2026-11-01T05:30:00+05:30",
      observed_last_display: "2026-11-02T04:30:00+05:30",
      freshness_seconds: 3600,
      is_stale: false,
      coverage_percentage: 100,
      distribution: {
        count: 24,
        missing_count: 0,
        valid_zero_count: 2,
        min: 0,
        max: 90,
        mean: 35.5,
        median: 31.0,
        std: 18.2,
        p10: 15,
        p25: 22,
        p75: 44,
        p90: 60,
        p95: 75,
      },
      series: [],
      trend: {
        direction: "stable",
        slope_per_day: 0,
        r_squared: 0,
        buckets_evaluated: 1,
        note: "Single bucket",
      },
      period_comparison: {
        status: "completed",
        baseline_label: "Earlier",
        recent_label: "Recent",
        baseline_count: 12,
        recent_count: 12,
        baseline_mean: 34,
        recent_mean: 37,
        absolute_delta: 3,
        percent_change: 8.8,
        note: "Split comparison",
      },
    },
    provenance: null,
    licenses: [],
    executed_at_utc: "2026-11-05T01:00:00Z",
  };
}

describe("Phase 5 Research Workspace & Exports", () => {
  it("supports creating, restoring, running, comparing, exporting CSV/PDF, AI context, and deleting workspaces", async () => {
    const user = userEvent.setup();
    const client = new AirScopeApiClient("http://localhost:8000");

    const runA = makeRun("run-aaaa1111", "Asia/Kolkata", 95.0);
    const runB = makeRun("run-bbbb2222", "UTC", 91.5);
    let workspacesList: WorkspaceRecord[] = [WORKSPACE];
    const runsList: ResearchRunRecord[] = [runA, runB];

    vi.spyOn(client, "getHealth").mockResolvedValue({
      status: "ok",
      meta: null,
      provenance: null,
      data: {
        service: "airscope-lab-backend",
        version: "0.5.0",
        environment: "test",
        timestamp_utc: "2026-11-05T00:00:00Z",
        openaq_sdk_version: "1.2.0",
        openaq_configured: true,
        openaq_key_format_valid: true,
        database_backend: "sqlite",
        database_migrations_applied: 2,
        ai_enabled: false,
        ai_provider: "none",
        cache: { enabled: true, ttl_seconds: 900, memory_entries: 0, disk_enabled: false },
        rate_limit: { configured_max_per_minute: 50 },
      } satisfies HealthStatus,
    });
    vi.spyOn(client, "listLocations").mockResolvedValue({
      status: "ok",
      data: [STATION],
      meta: null,
      provenance: null,
    });
    vi.spyOn(client, "listWorkspaces").mockImplementation(async () => ({
      status: "ok",
      data: workspacesList,
      meta: null,
      provenance: null,
    }));
    vi.spyOn(client, "createWorkspace").mockImplementation(async (payload) => {
      const created: WorkspaceRecord = { ...WORKSPACE, id: "ws-22222222", name: payload.name };
      workspacesList = [created, ...workspacesList];
      return { status: "ok", data: created, meta: null, provenance: null };
    });
    vi.spyOn(client, "deleteWorkspace").mockImplementation(async (id) => {
      workspacesList = workspacesList.filter((w) => w.id !== id);
      return {
        status: "ok",
        data: { deleted: true, workspace_id: id },
        meta: null,
        provenance: null,
      };
    });
    vi.spyOn(client, "listRuns").mockImplementation(async () => ({
      status: "ok",
      data: runsList,
      meta: null,
      provenance: null,
    }));
    vi.spyOn(client, "runWorkspace").mockResolvedValue({
      status: "ok",
      data: runA,
      meta: null,
      provenance: null,
    });
    vi.spyOn(client, "compareRuns").mockResolvedValue({
      status: "ok",
      data: {
        run_a_id: runA.id,
        run_b_id: runB.id,
        configuration_differences: [
          { field: "display_timezone", run_a_value: "Asia/Kolkata", run_b_value: "UTC", delta: null },
        ],
        metric_differences: [
          { field: "quality_overall_score", run_a_value: 95.0, run_b_value: 91.5, delta: -3.5 },
        ],
        note: "Comparison computed.",
      } satisfies RunComparisonResult,
      meta: null,
      provenance: null,
    });
    vi.spyOn(client, "getRunAiContext").mockResolvedValue({
      status: "ok",
      data: {
        status: "disabled",
        provider: "disabled",
        summary_text: null,
        caveat_notice: "AI research integration is disabled by default.",
        grounded_source_references: {
          source_platform: "OpenAQ API v3",
          endpoint: "/v3/sensors/501/hours",
          ingestion_run_id: "ing-12345678",
          research_run_id: runA.id,
          retrieved_at_utc: "2026-11-05T00:00:00Z",
          licenses: [],
        },
        research_context: {
          run_id: runA.id,
          workspace_id: WORKSPACE.id,
          station_label: "Shivajinagar (#8118)",
          sensor_id: 501,
          parameter_name: "pm25",
          unit: "µg/m³",
          granularity: "hours",
          display_timezone: "Asia/Kolkata",
          executed_at_utc: "2026-11-05T01:00:00Z",
          analysis_summary: {
            data_sufficiency: "sufficient",
            records_evaluated: 24,
            quality_score: 95.0,
            quality_grade: "excellent",
            missing_value_percentage: 0,
            valid_zero_count: 2,
            anomaly_flags_count: 0,
            analytics_mean: 35.5,
            analytics_median: 31.0,
            trend_direction: "stable",
            caveats: [],
          },
          source_references: {
            source_platform: "OpenAQ API v3",
            endpoint: "/v3/sensors/501/hours",
            ingestion_run_id: "ing-12345678",
            research_run_id: runA.id,
            retrieved_at_utc: "2026-11-05T00:00:00Z",
            licenses: [],
          },
          ai_config: {
            ai_enabled: false,
            ai_provider: "none",
            ai_model_id: null,
            external_transmission_allowed: false,
          },
        },
      } satisfies AIExplanationResponse,
      meta: null,
      provenance: null,
    });

    const csvSpy = vi
      .spyOn(client, "downloadRunCsv")
      .mockResolvedValue({ filename: "airscope_run_run-aaaa_measurements.csv", blob: new Blob() });
    const pdfSpy = vi
      .spyOn(client, "downloadRunPdf")
      .mockResolvedValue({ filename: "airscope_report_run-aaaa.pdf", blob: new Blob() });

    render(<App client={client} initialSection="workspace" />);

    expect((await screen.findAllByText("Pune PM2.5 Baseline")).length).toBeGreaterThanOrEqual(1);
    expect(await screen.findByText(/Status: disabled · Provider: disabled/i)).toBeInTheDocument();

    // Restore workspace into active scope, then save a new workspace
    await user.click(screen.getByRole("button", { name: /restore/i }));
    expect(await screen.findByText(/Restored workspace "Pune PM2\.5 Baseline"/i)).toBeInTheDocument();

    await user.type(screen.getByPlaceholderText(/Pune PM2\.5 Winter Audit/i), "Pune Follow-Up");
    await user.click(screen.getByRole("button", { name: /save workspace/i }));
    await waitFor(() => expect(client.createWorkspace).toHaveBeenCalled());

    // Execute run from workspace
    const executeButtons = screen.getAllByRole("button", { name: /execute run/i });
    await user.click(executeButtons[0]);
    await waitFor(() => expect(client.runWorkspace).toHaveBeenCalled());

    // Compare Run A vs Run B
    await user.click(screen.getByRole("button", { name: /compare runs/i }));
    expect(await screen.findByText(/Configuration Differences \(1\)/i)).toBeInTheDocument();
    expect(screen.getByText(/quality_overall_score/i)).toBeInTheDocument();

    // Export CSV & PDF
    await user.click(screen.getByRole("button", { name: "CSV: Measurements" }));
    await waitFor(() => expect(csvSpy).toHaveBeenCalledWith(runA.id, "measurements"));
    await user.click(screen.getByRole("button", { name: /download pdf report/i }));
    await waitFor(() => expect(pdfSpy).toHaveBeenCalledWith(runA.id));

    // Export failure surfaces ErrorBanner cleanly
    pdfSpy.mockRejectedValueOnce(
      new ApiClientError("PDF export failed.", { statusCode: 500, errorCode: "export_error" })
    );
    await user.click(screen.getByRole("button", { name: /download pdf report/i }));
    expect(await screen.findByText("PDF export failed.")).toBeInTheDocument();

    // Delete workspace
    const primaryNav = screen.getByRole("navigation", { name: "Primary workbench navigation" });
    expect(within(primaryNav).getByRole("button", { name: "Research Workspace" })).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Delete workspace Pune Follow-Up" }));
    await waitFor(() => expect(client.deleteWorkspace).toHaveBeenCalled());
  });
});
