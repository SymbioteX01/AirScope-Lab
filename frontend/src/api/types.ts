/** TypeScript contracts mirroring AirScope Lab FastAPI Pydantic v2 schemas. */

export type NavSection =
  | "overview"
  | "explore"
  | "workbench"
  | "quality"
  | "anomalies"
  | "analytics"
  | "workspace"
  | "methodology";

export type IndiaPreset = "pune" | "maharashtra" | "india";
export type MeasurementGranularity = "measurements" | "hours" | "days" | "years";
export type AnalyticsGranularity = "hourly" | "daily" | "monthly";
export type DataSourceMode = "auto" | "stored" | "live";
export type DisplayTimezone = "UTC" | "Asia/Kolkata";
export type AnomalyMethod = "iqr" | "zscore" | "modified_zscore" | "rolling";

export interface LicenseMetadata {
  id: number;
  name: string;
  commercial_use_allowed: boolean | null;
  attribution_required: boolean | null;
  share_alike_required: boolean | null;
  modification_allowed: boolean | null;
  redistribution_allowed: boolean | null;
  source_url: string | null;
}

export interface RateLimitSnapshot {
  configured_max_per_minute?: number;
  upstream_limit?: number | null;
  upstream_remaining?: number | null;
  upstream_used?: number | null;
  upstream_reset_seconds?: number | null;
  client_pause_remaining_seconds?: number | null;
}

export interface ProvenanceMetadata {
  source_platform: string;
  sdk_name: string;
  sdk_version: string;
  retrieved_at_utc: string;
  endpoint: string;
  query_params: Record<string, unknown>;
  cache_hit: boolean;
  pages_fetched: number;
  rate_limit: RateLimitSnapshot;
  non_affiliation_notice: string;
  attribution_notice: string;
  licenses: LicenseMetadata[];
}

export interface PaginationMeta {
  page: number;
  limit: number;
  found: number | string | null;
  returned: number;
  pages_fetched: number;
  truncated: boolean;
}

export interface APIEnvelope<T> {
  status: "ok";
  data: T;
  meta: PaginationMeta | null;
  provenance: ProvenanceMetadata | null;
}

export interface ErrorEnvelope {
  status: "error";
  error_code: string;
  message: string;
  details: Record<string, unknown>;
}

export interface HealthStatus {
  service: string;
  version: string;
  environment: string;
  timestamp_utc: string;
  openaq_sdk_version: string;
  openaq_configured: boolean;
  openaq_key_format_valid: boolean;
  database_backend: string;
  database_migrations_applied: number;
  ai_enabled?: boolean;
  ai_provider?: string;
  cache: {
    enabled: boolean;
    ttl_seconds: number;
    memory_entries: number;
    disk_enabled: boolean;
  };
  rate_limit: RateLimitSnapshot;
}

export interface NormalizedCoordinates {
  latitude: number;
  longitude: number;
}

export interface NormalizedEntityRef {
  id: number | null;
  name: string;
}

export interface NormalizedCountry {
  id: number | null;
  code: string | null;
  name: string;
}

export interface NormalizedCoverage {
  expected_count: number | null;
  expected_interval: string | null;
  observed_count: number | null;
  observed_interval: string | null;
  percent_complete: number | null;
  percent_coverage: number | null;
  datetime_from_utc: string | null;
  datetime_to_utc: string | null;
}

export interface NormalizedSummary {
  min: number | null;
  q02: number | null;
  q25: number | null;
  median: number | null;
  q75: number | null;
  q98: number | null;
  max: number | null;
  sd: number | null;
  avg: number | null;
}

export interface NormalizedSensorSummary {
  id: number;
  name: string;
  parameter_id: number | null;
  parameter_name: string;
  parameter_display_name: string | null;
  units: string;
  datetime_first_utc: string | null;
  datetime_last_utc: string | null;
  coverage: NormalizedCoverage | null;
  latest_value: number | null;
  latest_datetime_utc: string | null;
  summary: NormalizedSummary | null;
}

export interface NormalizedLocation {
  id: number;
  name: string;
  locality: string | null;
  timezone: string | null;
  country: NormalizedCountry | null;
  owner: NormalizedEntityRef | null;
  provider: NormalizedEntityRef | null;
  is_mobile: boolean | null;
  is_monitor: boolean | null;
  instruments: NormalizedEntityRef[];
  sensors: NormalizedSensorSummary[];
  coordinates: NormalizedCoordinates | null;
  bounds: [number, number, number, number] | null;
  distance_meters: number | null;
  datetime_first_utc: string | null;
  datetime_last_utc: string | null;
  freshness_seconds: number | null;
  license_ids: number[];
}

export interface NormalizedLatestReading {
  locations_id: number;
  sensors_id: number;
  datetime_utc: string | null;
  datetime_local: string | null;
  value: number | null;
  is_missing: boolean;
  is_zero: boolean;
  coordinates: NormalizedCoordinates | null;
}

export interface NormalizedMeasurement {
  period_label: string | null;
  interval: string | null;
  datetime_from_utc: string | null;
  datetime_to_utc: string | null;
  datetime_from_local: string | null;
  datetime_to_local: string | null;
  parameter_id: number | null;
  parameter_name: string;
  parameter_display_name: string | null;
  raw_value: number | null;
  raw_unit: string;
  normalized_value: number | null;
  normalized_unit: string;
  unit_conversion_note: string | null;
  is_missing: boolean;
  is_zero: boolean;
  quality_flags: string[];
  coverage: NormalizedCoverage | null;
  summary: NormalizedSummary | null;
}

export interface IngestionRunSummary {
  run_id: string;
  sensor_id: number;
  data_granularity: string;
  records_received: number;
  records_inserted: number;
  records_deduplicated: number;
}

export interface QualityConfig {
  expected_interval_seconds?: number | null;
  gap_multiplier?: number;
  stale_after_hours?: number;
  future_skew_tolerance_seconds?: number;
  flatline_zero_run_threshold?: number;
  allow_negative_values?: boolean;
}

export interface MetricScore {
  name: string;
  score: number;
  weight: number;
  weighted_contribution: number;
  explanation: string;
}

export interface GapInterval {
  start_utc: string;
  end_utc: string;
  duration_seconds: number;
  missing_intervals_estimated: number;
}

export interface QualityIssue {
  code: string;
  severity: "info" | "warning" | "critical";
  count: number;
  message: string;
  sample_timestamps_utc: string[];
}

export interface QualityCounts {
  total_records_received: number;
  valid_records_count: number;
  valid_zero_count: number;
  missing_value_records_count: number;
  missing_expected_buckets_count: number;
  effective_expected_count: number;
  missing_value_percentage: number;
  duplicate_exact_count: number;
  duplicate_conflicting_count: number;
  invalid_timestamp_count: number;
  negative_value_count: number;
  suspicious_extreme_count: number;
  inconsistent_unit_count: number;
  flatline_zero_runs_count: number;
}

export interface TemporalCoverageSummary {
  observed_first_utc: string | null;
  observed_last_utc: string | null;
  expected_interval_seconds: number | null;
  interval_source: "configured" | "inferred_median" | "unavailable";
  observed_interval_median_seconds: number | null;
  observed_interval_p10_seconds: number | null;
  observed_interval_p90_seconds: number | null;
  temporal_coverage_percentage: number;
  freshness_seconds: number | null;
  is_stale: boolean | null;
}

export interface QualityAuditReport {
  sensor_id: number | null;
  parameter_name: string | null;
  overall_score: number;
  quality_grade: "excellent" | "good" | "fair" | "poor" | "insufficient_data";
  score_formula_note: string;
  metric_scores: MetricScore[];
  counts: QualityCounts;
  temporal_coverage: TemporalCoverageSummary;
  units_observed: string[];
  normalized_units_observed: string[];
  total_gaps_count: number;
  gaps: GapInterval[];
  issues: QualityIssue[];
  record_flags_summary: Record<string, number>;
}

export interface AnomalyRecord {
  timestamp_utc: string;
  timestamp_display: string;
  display_timezone: DisplayTimezone;
  original_value: number | null;
  raw_unit: string;
  normalized_value: number;
  normalized_unit: string;
  method: AnomalyMethod;
  score: number;
  threshold: number;
  direction: "high" | "low";
  classification: "statistical_flag_requires_investigation";
  explanation: string;
}

export interface MethodSummary {
  method: AnomalyMethod;
  status: "completed" | "skipped_insufficient_samples" | "skipped_zero_dispersion";
  flagged_count: number;
  threshold: number;
  parameters: Record<string, number>;
  note: string;
}

export interface AnomalyDetectionReport {
  sensor_id: number | null;
  parameter_name: string | null;
  total_records_received: number;
  valid_samples_evaluated: number;
  skipped_missing_or_invalid_count: number;
  display_timezone: DisplayTimezone;
  disclaimer: string;
  method_summaries: MethodSummary[];
  anomalies: AnomalyRecord[];
}

export interface DistributionStats {
  count: number;
  missing_count: number;
  valid_zero_count: number;
  min: number | null;
  max: number | null;
  mean: number | null;
  median: number | null;
  std: number | null;
  p10: number | null;
  p25: number | null;
  p75: number | null;
  p90: number | null;
  p95: number | null;
}

export interface AggregatedBucket {
  bucket_start_utc: string;
  bucket_start_display: string;
  bucket_label: string;
  count: number;
  missing_count: number;
  valid_zero_count: number;
  min: number | null;
  max: number | null;
  mean: number | null;
  median: number | null;
  std: number | null;
}

export interface TrendSummary {
  direction: "increasing" | "decreasing" | "stable" | "insufficient_data";
  slope_per_day: number | null;
  r_squared: number | null;
  buckets_evaluated: number;
  note: string;
}

export interface PeriodComparison {
  status: "completed" | "insufficient_data";
  baseline_label: string | null;
  recent_label: string | null;
  baseline_count: number;
  recent_count: number;
  baseline_mean: number | null;
  recent_mean: number | null;
  absolute_delta: number | null;
  percent_change: number | null;
  note: string;
}

export interface HistoricalAnalyticsReport {
  sensor_id: number | null;
  parameter_name: string | null;
  unit: string | null;
  granularity: AnalyticsGranularity;
  display_timezone: DisplayTimezone;
  observed_first_utc: string | null;
  observed_last_utc: string | null;
  observed_first_display: string | null;
  observed_last_display: string | null;
  freshness_seconds: number | null;
  is_stale: boolean | null;
  coverage_percentage: number;
  distribution: DistributionStats;
  series: AggregatedBucket[];
  trend: TrendSummary;
  period_comparison: PeriodComparison;
}

export interface SensorWorkbenchSummary {
  sensor_id: number;
  data_source_used: "stored" | "live";
  records_evaluated: number;
  latest_ingestion_run: Record<string, unknown> | null;
  quality: QualityAuditReport;
  anomalies: AnomalyDetectionReport;
  analytics: HistoricalAnalyticsReport;
  time_series_preview: NormalizedMeasurement[];
}

export type ExportDatasetType =
  | "measurements"
  | "quality"
  | "anomalies"
  | "analytics"
  | "run_metadata";

export interface AnalyticsConfig {
  granularity?: AnalyticsGranularity;
  display_timezone?: DisplayTimezone;
  stale_after_hours?: number;
}

export interface AnomalyConfig {
  methods?: AnomalyMethod[];
  min_samples?: number;
  iqr_multiplier?: number;
  zscore_threshold?: number;
  modified_zscore_threshold?: number;
  rolling_window?: number;
  rolling_z_threshold?: number;
  display_timezone?: DisplayTimezone;
}

export interface WorkspaceCreate {
  name: string;
  description?: string | null;
  location_id: number;
  location_name?: string | null;
  sensor_id: number;
  parameter_name?: string | null;
  parameter_display_name?: string | null;
  units?: string | null;
  data_granularity: MeasurementGranularity;
  datetime_from_utc?: string | null;
  datetime_to_utc?: string | null;
  date_from?: string | null;
  date_to?: string | null;
  display_timezone: DisplayTimezone;
  source_mode: DataSourceMode;
  quality_config?: QualityConfig;
  anomaly_config?: AnomalyConfig;
  analytics_config?: AnalyticsConfig;
  notes?: string | null;
}

export type WorkspaceUpdate = Partial<WorkspaceCreate>;

export interface WorkspaceRecord {
  id: string;
  name: string;
  description: string | null;
  location_id: number;
  location_name: string | null;
  sensor_id: number;
  parameter_name: string | null;
  parameter_display_name: string | null;
  units: string | null;
  data_granularity: MeasurementGranularity;
  datetime_from_utc: string | null;
  datetime_to_utc: string | null;
  date_from: string | null;
  date_to: string | null;
  display_timezone: DisplayTimezone;
  source_mode: DataSourceMode;
  quality_config: QualityConfig;
  anomaly_config: AnomalyConfig;
  analytics_config: AnalyticsConfig;
  notes: string | null;
  created_at_utc: string;
  updated_at_utc: string;
}

export interface RunExecuteRequest {
  workspace_id?: string | null;
  location_id: number;
  location_name?: string | null;
  sensor_id: number;
  parameter_name?: string | null;
  units?: string | null;
  data_granularity: MeasurementGranularity;
  datetime_from_utc?: string | null;
  datetime_to_utc?: string | null;
  date_from?: string | null;
  date_to?: string | null;
  display_timezone: DisplayTimezone;
  source_mode: DataSourceMode;
  quality_config?: QualityConfig;
  anomaly_config?: AnomalyConfig;
  analytics_config?: AnalyticsConfig;
  limit?: number;
  max_pages?: number;
}

export interface ResearchRunRecord {
  id: string;
  workspace_id: string | null;
  workspace_name_snapshot: string | null;
  location_id: number;
  location_name: string | null;
  sensor_id: number;
  parameter_name: string | null;
  units: string | null;
  data_granularity: MeasurementGranularity;
  datetime_from_utc: string | null;
  datetime_to_utc: string | null;
  date_from: string | null;
  date_to: string | null;
  display_timezone: DisplayTimezone;
  source_mode: DataSourceMode;
  data_source_used: "stored" | "live" | null;
  ingestion_run_id: string | null;
  records_evaluated: number;
  status: "success" | "partial_success" | "failed";
  error_message: string | null;
  quality_config: QualityConfig;
  quality_result: QualityAuditReport | null;
  anomaly_config: AnomalyConfig;
  anomaly_result: AnomalyDetectionReport | null;
  analytics_config: AnalyticsConfig;
  analytics_result: HistoricalAnalyticsReport | null;
  provenance: ProvenanceMetadata | null;
  licenses: LicenseMetadata[];
  executed_at_utc: string;
}

export interface RunComparisonDiffItem {
  field: string;
  run_a_value: unknown;
  run_b_value: unknown;
  delta: number | null;
}

export interface RunComparisonResult {
  run_a_id: string;
  run_b_id: string;
  configuration_differences: RunComparisonDiffItem[];
  metric_differences: RunComparisonDiffItem[];
  note: string;
}

export interface AIConfigSnapshot {
  ai_enabled: boolean;
  ai_provider: "none" | "local" | "external";
  ai_model_id: string | null;
  external_transmission_allowed: boolean;
}

export interface SourceReference {
  source_platform: string;
  endpoint: string | null;
  ingestion_run_id: string | null;
  research_run_id: string;
  retrieved_at_utc: string | null;
  licenses: LicenseMetadata[];
}

export interface StructuredAnalysisRepresentation {
  data_sufficiency: "sufficient" | "partial" | "insufficient";
  records_evaluated: number;
  quality_score: number | null;
  quality_grade: string | null;
  missing_value_percentage: number | null;
  valid_zero_count: number | null;
  anomaly_flags_count: number | null;
  analytics_mean: number | null;
  analytics_median: number | null;
  trend_direction: string | null;
  caveats: string[];
}

export interface ResearchContext {
  run_id: string;
  workspace_id: string | null;
  station_label: string;
  sensor_id: number;
  parameter_name: string | null;
  unit: string | null;
  granularity: string;
  display_timezone: string;
  executed_at_utc: string;
  analysis_summary: StructuredAnalysisRepresentation;
  source_references: SourceReference;
  ai_config: AIConfigSnapshot;
}

export interface AIExplanationResponse {
  status: "disabled" | "insufficient_data" | "completed";
  provider: string;
  summary_text: string | null;
  caveat_notice: string;
  grounded_source_references: SourceReference;
  research_context: ResearchContext;
}
