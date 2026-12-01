import type {
  AIExplanationResponse,
  APIEnvelope,
  AnalyticsGranularity,
  AnomalyDetectionReport,
  AnomalyMethod,
  DataSourceMode,
  DisplayTimezone,
  ErrorEnvelope,
  ExportDatasetType,
  HealthStatus,
  HistoricalAnalyticsReport,
  IndiaPreset,
  IngestionRunSummary,
  LicenseMetadata,
  MeasurementGranularity,
  NormalizedLatestReading,
  NormalizedLocation,
  NormalizedMeasurement,
  NormalizedSensorSummary,
  QualityAuditReport,
  QualityConfig,
  ResearchRunRecord,
  RunComparisonResult,
  RunExecuteRequest,
  SensorWorkbenchSummary,
  WorkspaceCreate,
  WorkspaceRecord,
  WorkspaceUpdate,
} from "./types";

export class ApiClientError extends Error {
  readonly statusCode: number;
  readonly errorCode: string;
  readonly isNetworkError: boolean;
  readonly details: Record<string, unknown>;

  constructor(
    message: string,
    options: {
      statusCode?: number;
      errorCode?: string;
      isNetworkError?: boolean;
      details?: Record<string, unknown>;
    } = {}
  ) {
    super(message);
    this.name = "ApiClientError";
    this.statusCode = options.statusCode ?? 0;
    this.errorCode = options.errorCode ?? "unknown_error";
    this.isNetworkError = options.isNetworkError ?? false;
    this.details = options.details ?? {};
  }
}

export function isAbortError(err: unknown): boolean {
  return (
    (err instanceof DOMException && err.name === "AbortError") ||
    (err instanceof Error && err.name === "AbortError")
  );
}

export interface ListLocationsParams {
  preset?: IndiaPreset;
  iso?: string;
  monitor?: boolean;
  mobile?: boolean;
  page?: number;
  limit?: number;
  max_pages?: number;
}

export interface MeasurementQueryWindow {
  data?: MeasurementGranularity;
  datetime_from?: string;
  datetime_to?: string;
  date_from?: string;
  date_to?: string;
  page?: number;
  limit?: number;
  max_pages?: number;
}

export interface QualityQueryParams extends MeasurementQueryWindow {
  source?: DataSourceMode;
  expected_interval_seconds?: number;
  gap_multiplier?: number;
  stale_after_hours?: number;
}

export interface AnomalyQueryParams extends MeasurementQueryWindow {
  source?: DataSourceMode;
  methods?: AnomalyMethod[];
  min_samples?: number;
  iqr_multiplier?: number;
  zscore_threshold?: number;
  modified_zscore_threshold?: number;
  rolling_window?: number;
  rolling_z_threshold?: number;
  display_timezone?: DisplayTimezone;
}

export interface AnalyticsQueryParams extends MeasurementQueryWindow {
  source?: DataSourceMode;
  granularity?: AnalyticsGranularity;
  display_timezone?: DisplayTimezone;
  stale_after_hours?: number;
}

export interface SummaryQueryParams extends MeasurementQueryWindow {
  source?: DataSourceMode;
  granularity?: AnalyticsGranularity;
  display_timezone?: DisplayTimezone;
}

function buildQuery(params: Record<string, unknown>): string {
  const search = new URLSearchParams();
  for (const [key, val] of Object.entries(params)) {
    if (val === undefined || val === null || val === "") continue;
    search.set(key, String(val));
  }
  const qs = search.toString();
  return qs ? `?${qs}` : "";
}

function buildWindowParams(window: MeasurementQueryWindow): Record<string, unknown> {
  const data = window.data ?? "hours";
  const base: Record<string, unknown> = {
    data,
    page: window.page,
    limit: window.limit,
    max_pages: window.max_pages,
  };
  if (data === "measurements" || data === "hours") {
    base.datetime_from = window.datetime_from;
    base.datetime_to = window.datetime_to;
  } else {
    base.date_from = window.date_from;
    base.date_to = window.date_to;
  }
  return base;
}

export function resolveApiBaseUrl(): string {
  const raw = import.meta.env.VITE_API_BASE_URL as string | undefined;
  const fallback = "http://localhost:8000";
  return (raw && raw.trim() ? raw.trim() : fallback).replace(/\/+$/, "");
}

export class AirScopeApiClient {
  readonly baseUrl: string;

  constructor(baseUrl: string = resolveApiBaseUrl()) {
    this.baseUrl = baseUrl.replace(/\/+$/, "");
  }

  private async request<T>(
    path: string,
    options: {
      method?: "GET" | "POST" | "PATCH" | "DELETE";
      body?: unknown;
      signal?: AbortSignal;
    } = {}
  ): Promise<APIEnvelope<T>> {
    const url = `${this.baseUrl}${path}`;
    const headers: Record<string, string> = {};
    if (options.body !== undefined) {
      headers["Content-Type"] = "application/json";
    }

    let response: Response;
    try {
      response = await fetch(url, {
        method: options.method ?? "GET",
        headers,
        body: options.body !== undefined ? JSON.stringify(options.body) : undefined,
        signal: options.signal,
      });
    } catch (err) {
      if (isAbortError(err)) {
        throw err;
      }
      throw new ApiClientError(
        `Unable to reach AirScope backend at ${this.baseUrl}. Verify the FastAPI server is running.`,
        {
          statusCode: 0,
          errorCode: "backend_unreachable",
          isNetworkError: true,
        }
      );
    }

    let parsed: unknown = null;
    try {
      parsed = await response.json();
    } catch {
      parsed = null;
    }

    if (!response.ok) {
      const errBody = parsed as Partial<ErrorEnvelope> | null;
      throw new ApiClientError(
        errBody?.message || `Backend request failed with HTTP ${response.status}.`,
        {
          statusCode: response.status,
          errorCode: errBody?.error_code || `http_${response.status}`,
          isNetworkError: false,
          details: errBody?.details ?? {},
        }
      );
    }

    return parsed as APIEnvelope<T>;
  }

  getHealth(signal?: AbortSignal): Promise<APIEnvelope<HealthStatus>> {
    return this.request<HealthStatus>("/api/v1/health", { signal });
  }

  listLocations(
    params: ListLocationsParams = {},
    signal?: AbortSignal
  ): Promise<APIEnvelope<NormalizedLocation[]>> {
    const qs = buildQuery({
      preset: params.preset,
      iso: params.preset ? undefined : (params.iso ?? "IN"),
      monitor: params.monitor,
      mobile: params.mobile,
      page: params.page ?? 1,
      limit: params.limit ?? 50,
      max_pages: params.max_pages ?? 1,
    });
    return this.request<NormalizedLocation[]>(`/api/v1/locations${qs}`, { signal });
  }

  getLocation(locationId: number, signal?: AbortSignal): Promise<APIEnvelope<NormalizedLocation>> {
    return this.request<NormalizedLocation>(`/api/v1/locations/${locationId}`, { signal });
  }

  getLocationSensors(
    locationId: number,
    signal?: AbortSignal
  ): Promise<APIEnvelope<NormalizedSensorSummary[]>> {
    return this.request<NormalizedSensorSummary[]>(`/api/v1/locations/${locationId}/sensors`, {
      signal,
    });
  }

  getLocationLatest(
    locationId: number,
    signal?: AbortSignal
  ): Promise<APIEnvelope<NormalizedLatestReading[]>> {
    return this.request<NormalizedLatestReading[]>(`/api/v1/locations/${locationId}/latest`, {
      signal,
    });
  }

  getSensor(sensorId: number, signal?: AbortSignal): Promise<APIEnvelope<NormalizedSensorSummary>> {
    return this.request<NormalizedSensorSummary>(`/api/v1/sensors/${sensorId}`, { signal });
  }

  listMeasurements(
    sensorId: number,
    params: MeasurementQueryWindow = {},
    signal?: AbortSignal
  ): Promise<APIEnvelope<NormalizedMeasurement[]>> {
    const qs = buildQuery(buildWindowParams(params));
    return this.request<NormalizedMeasurement[]>(
      `/api/v1/sensors/${sensorId}/measurements${qs}`,
      { signal }
    );
  }

  ingestSensor(
    sensorId: number,
    params: MeasurementQueryWindow = {},
    signal?: AbortSignal
  ): Promise<APIEnvelope<IngestionRunSummary>> {
    const qs = buildQuery(buildWindowParams(params));
    return this.request<IngestionRunSummary>(`/api/v1/sensors/${sensorId}/ingest${qs}`, {
      method: "POST",
      signal,
    });
  }

  getQualityAudit(
    sensorId: number,
    params: QualityQueryParams = {},
    signal?: AbortSignal
  ): Promise<APIEnvelope<QualityAuditReport>> {
    const qs = buildQuery({
      ...buildWindowParams(params),
      source: params.source ?? "auto",
      expected_interval_seconds: params.expected_interval_seconds,
      gap_multiplier: params.gap_multiplier,
      stale_after_hours: params.stale_after_hours,
    });
    return this.request<QualityAuditReport>(`/api/v1/sensors/${sensorId}/quality${qs}`, {
      signal,
    });
  }

  runCustomQualityAudit(
    sensorId: number,
    config: QualityConfig,
    params: MeasurementQueryWindow & { source?: DataSourceMode } = {},
    signal?: AbortSignal
  ): Promise<APIEnvelope<QualityAuditReport>> {
    const qs = buildQuery({
      ...buildWindowParams(params),
      source: params.source ?? "auto",
    });
    return this.request<QualityAuditReport>(`/api/v1/sensors/${sensorId}/quality${qs}`, {
      method: "POST",
      body: config,
      signal,
    });
  }

  getAnomalies(
    sensorId: number,
    params: AnomalyQueryParams = {},
    signal?: AbortSignal
  ): Promise<APIEnvelope<AnomalyDetectionReport>> {
    const qs = buildQuery({
      ...buildWindowParams(params),
      source: params.source ?? "auto",
      methods: params.methods?.length ? params.methods.join(",") : undefined,
      min_samples: params.min_samples,
      iqr_multiplier: params.iqr_multiplier,
      zscore_threshold: params.zscore_threshold,
      modified_zscore_threshold: params.modified_zscore_threshold,
      rolling_window: params.rolling_window,
      rolling_z_threshold: params.rolling_z_threshold,
      display_timezone: params.display_timezone ?? "Asia/Kolkata",
    });
    return this.request<AnomalyDetectionReport>(`/api/v1/sensors/${sensorId}/anomalies${qs}`, {
      signal,
    });
  }

  getAnalytics(
    sensorId: number,
    params: AnalyticsQueryParams = {},
    signal?: AbortSignal
  ): Promise<APIEnvelope<HistoricalAnalyticsReport>> {
    const qs = buildQuery({
      ...buildWindowParams(params),
      source: params.source ?? "auto",
      granularity: params.granularity ?? "daily",
      display_timezone: params.display_timezone ?? "Asia/Kolkata",
      stale_after_hours: params.stale_after_hours,
    });
    return this.request<HistoricalAnalyticsReport>(`/api/v1/sensors/${sensorId}/analytics${qs}`, {
      signal,
    });
  }

  getWorkbenchSummary(
    sensorId: number,
    params: SummaryQueryParams = {},
    signal?: AbortSignal
  ): Promise<APIEnvelope<SensorWorkbenchSummary>> {
    const qs = buildQuery({
      ...buildWindowParams(params),
      source: params.source ?? "auto",
      granularity: params.granularity ?? "daily",
      display_timezone: params.display_timezone ?? "Asia/Kolkata",
    });
    return this.request<SensorWorkbenchSummary>(`/api/v1/sensors/${sensorId}/summary${qs}`, {
      signal,
    });
  }

  listLicenses(signal?: AbortSignal): Promise<APIEnvelope<LicenseMetadata[]>> {
    return this.request<LicenseMetadata[]>("/api/v1/licenses", { signal });
  }

  listWorkspaces(signal?: AbortSignal): Promise<APIEnvelope<WorkspaceRecord[]>> {
    return this.request<WorkspaceRecord[]>("/api/v1/workspaces", { signal });
  }

  createWorkspace(
    payload: WorkspaceCreate,
    signal?: AbortSignal
  ): Promise<APIEnvelope<WorkspaceRecord>> {
    return this.request<WorkspaceRecord>("/api/v1/workspaces", {
      method: "POST",
      body: payload,
      signal,
    });
  }

  updateWorkspace(
    workspaceId: string,
    payload: WorkspaceUpdate,
    signal?: AbortSignal
  ): Promise<APIEnvelope<WorkspaceRecord>> {
    return this.request<WorkspaceRecord>(`/api/v1/workspaces/${workspaceId}`, {
      method: "PATCH",
      body: payload,
      signal,
    });
  }

  deleteWorkspace(
    workspaceId: string,
    signal?: AbortSignal
  ): Promise<APIEnvelope<{ deleted: boolean; workspace_id: string }>> {
    return this.request<{ deleted: boolean; workspace_id: string }>(
      `/api/v1/workspaces/${workspaceId}`,
      { method: "DELETE", signal }
    );
  }

  runWorkspace(workspaceId: string, signal?: AbortSignal): Promise<APIEnvelope<ResearchRunRecord>> {
    return this.request<ResearchRunRecord>(`/api/v1/workspaces/${workspaceId}/run`, {
      method: "POST",
      signal,
    });
  }

  listRuns(
    params: { workspace_id?: string; sensor_id?: number; limit?: number } = {},
    signal?: AbortSignal
  ): Promise<APIEnvelope<ResearchRunRecord[]>> {
    const qs = buildQuery(params);
    return this.request<ResearchRunRecord[]>(`/api/v1/runs${qs}`, { signal });
  }

  executeRun(
    payload: RunExecuteRequest,
    signal?: AbortSignal
  ): Promise<APIEnvelope<ResearchRunRecord>> {
    return this.request<ResearchRunRecord>("/api/v1/runs/execute", {
      method: "POST",
      body: payload,
      signal,
    });
  }

  getRun(runId: string, signal?: AbortSignal): Promise<APIEnvelope<ResearchRunRecord>> {
    return this.request<ResearchRunRecord>(`/api/v1/runs/${runId}`, { signal });
  }

  compareRuns(
    runAId: string,
    runBId: string,
    signal?: AbortSignal
  ): Promise<APIEnvelope<RunComparisonResult>> {
    const qs = buildQuery({ run_a: runAId, run_b: runBId });
    return this.request<RunComparisonResult>(`/api/v1/runs/compare${qs}`, { signal });
  }

  getRunAiContext(
    runId: string,
    signal?: AbortSignal
  ): Promise<APIEnvelope<AIExplanationResponse>> {
    return this.request<AIExplanationResponse>(`/api/v1/runs/${runId}/ai-context`, { signal });
  }

  async downloadFile(
    path: string,
    fallbackFilename: string,
    signal?: AbortSignal
  ): Promise<{ filename: string; blob: Blob }> {
    const url = `${this.baseUrl}${path}`;
    let response: Response;
    try {
      response = await fetch(url, { method: "GET", signal });
    } catch (err) {
      if (isAbortError(err)) throw err;
      throw new ApiClientError(
        `Unable to reach AirScope backend at ${this.baseUrl} for export download.`,
        { statusCode: 0, errorCode: "backend_unreachable", isNetworkError: true }
      );
    }
    if (!response.ok) {
      let parsed: Partial<ErrorEnvelope> | null = null;
      try {
        parsed = (await response.json()) as Partial<ErrorEnvelope>;
      } catch {
        parsed = null;
      }
      throw new ApiClientError(
        parsed?.message || `Export download failed with HTTP ${response.status}.`,
        {
          statusCode: response.status,
          errorCode: parsed?.error_code || `http_${response.status}`,
          details: parsed?.details ?? {},
        }
      );
    }

    const blob = await response.blob();
    const disp = response.headers.get("Content-Disposition") ?? "";
    const match = /filename="?([^";]+)"?/i.exec(disp);
    const filename = match?.[1] || fallbackFilename;
    if (typeof window !== "undefined" && typeof URL.createObjectURL === "function") {
      const objectUrl = URL.createObjectURL(blob);
      const anchor = document.createElement("a");
      anchor.href = objectUrl;
      anchor.download = filename;
      document.body.appendChild(anchor);
      anchor.click();
      anchor.remove();
      URL.revokeObjectURL(objectUrl);
    }
    return { filename, blob };
  }

  downloadRunCsv(
    runId: string,
    dataset: ExportDatasetType,
    signal?: AbortSignal
  ): Promise<{ filename: string; blob: Blob }> {
    const qs = buildQuery({ dataset });
    return this.downloadFile(
      `/api/v1/runs/${runId}/export/csv${qs}`,
      `airscope_run_${runId.slice(0, 8)}_${dataset}.csv`,
      signal
    );
  }

  downloadRunPdf(
    runId: string,
    signal?: AbortSignal
  ): Promise<{ filename: string; blob: Blob }> {
    return this.downloadFile(
      `/api/v1/runs/${runId}/export/pdf`,
      `airscope_report_${runId.slice(0, 8)}.pdf`,
      signal
    );
  }

  downloadSensorCsv(
    sensorId: number,
    params: MeasurementQueryWindow & {
      dataset: "measurements" | "quality" | "anomalies" | "analytics";
      source?: DataSourceMode;
      granularity?: AnalyticsGranularity;
      display_timezone?: DisplayTimezone;
    },
    signal?: AbortSignal
  ): Promise<{ filename: string; blob: Blob }> {
    const qs = buildQuery({
      ...buildWindowParams(params),
      dataset: params.dataset,
      source: params.source ?? "auto",
      granularity: params.granularity ?? "daily",
      display_timezone: params.display_timezone ?? "Asia/Kolkata",
    });
    return this.downloadFile(
      `/api/v1/sensors/${sensorId}/export/csv${qs}`,
      `airscope_sensor_${sensorId}_${params.dataset}.csv`,
      signal
    );
  }
}

export const apiClient = new AirScopeApiClient();
