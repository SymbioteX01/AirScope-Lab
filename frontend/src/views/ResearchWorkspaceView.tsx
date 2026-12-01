import React, { useCallback, useEffect, useState } from "react";
import {
  BotOff,
  Download,
  FileText,
  GitCompare,
  Play,
  Plus,
  RotateCcw,
  Trash2,
} from "lucide-react";
import { ApiClientError, isAbortError } from "../api/client";
import type {
  AIExplanationResponse,
  ExportDatasetType,
  ResearchRunRecord,
  RunComparisonResult,
  WorkspaceRecord,
} from "../api/types";
import { MetricCard } from "../components/MetricCard";
import { ProvenancePanel } from "../components/ProvenancePanel";
import { EmptyState, ErrorBanner, LoadingSkeleton } from "../components/StateViews";
import { useWorkbench } from "../context/WorkbenchContext";
import { formatNumber, formatTimestamp, toUtcIsoOrUndefined } from "../utils/format";

export const ResearchWorkspaceView: React.FC = () => {
  const {
    client,
    selectedStation,
    selectedSensor,
    selectSensor,
    setActiveSection,
    displayTimezone,
    setDisplayTimezone,
    sourceMode,
    setSourceMode,
    queryWindow,
    setQueryWindow,
  } = useWorkbench();

  const [workspaces, setWorkspaces] = useState<WorkspaceRecord[]>([]);
  const [runs, setRuns] = useState<ResearchRunRecord[]>([]);
  const [selectedRun, setSelectedRun] = useState<ResearchRunRecord | null>(null);
  const [aiContext, setAiContext] = useState<AIExplanationResponse | null>(null);

  const [loading, setLoading] = useState(true);
  const [actionBusy, setActionBusy] = useState(false);
  const [error, setError] = useState<ApiClientError | null>(null);
  const [statusMessage, setStatusMessage] = useState<string | null>(null);

  // Create / Edit Workspace form state
  const [editingId, setEditingId] = useState<string | null>(null);
  const [wsName, setWsName] = useState("");
  const [wsDesc, setWsDesc] = useState("");
  const [wsNotes, setWsNotes] = useState("");

  // Comparison selector state
  const [compareA, setCompareA] = useState("");
  const [compareB, setCompareB] = useState("");
  const [comparison, setComparison] = useState<RunComparisonResult | null>(null);

  const loadWorkspacesAndRuns = useCallback(
    (signal?: AbortSignal) => {
      setLoading(true);
      setError(null);
      Promise.all([client.listWorkspaces(signal), client.listRuns({ limit: 50 }, signal)])
        .then(([wsRes, runRes]) => {
          setWorkspaces(wsRes.data);
          setRuns(runRes.data);
          if (runRes.data.length > 0) {
            setSelectedRun((prev) => prev ?? runRes.data[0]);
          }
          setLoading(false);
        })
        .catch((err: unknown) => {
          if (isAbortError(err)) return;
          setError(
            err instanceof ApiClientError
              ? err
              : new ApiClientError(err instanceof Error ? err.message : "Failed to load workspaces.")
          );
          setLoading(false);
        });
    },
    [client]
  );

  useEffect(() => {
    const controller = new AbortController();
    loadWorkspacesAndRuns(controller.signal);
    return () => controller.abort();
  }, [loadWorkspacesAndRuns]);

  useEffect(() => {
    if (runs.length === 0) return;
    const validIds = new Set(runs.map((r) => r.id));
    const resolvedA = compareA && validIds.has(compareA) ? compareA : runs[0].id;
    if (resolvedA !== compareA) {
      setCompareA(resolvedA);
    }
    if (runs.length > 1) {
      const needsB = !compareB || !validIds.has(compareB) || compareB === resolvedA;
      if (needsB) {
        const distinctB = runs.find((r) => r.id !== resolvedA)?.id ?? "";
        if (distinctB !== compareB) setCompareB(distinctB);
      }
    }
  }, [runs, compareA, compareB]);

  useEffect(() => {
    if (!selectedRun) {
      setAiContext(null);
      return;
    }
    const controller = new AbortController();
    client
      .getRunAiContext(selectedRun.id, controller.signal)
      .then((res) => setAiContext(res.data))
      .catch(() => {
        if (!controller.signal.aborted) setAiContext(null);
      });
    return () => controller.abort();
  }, [client, selectedRun]);

  const handleSaveWorkspace = (e: React.FormEvent) => {
    e.preventDefault();
    if (!wsName.trim()) return;
    if (!editingId && (!selectedStation || !selectedSensor)) return;

    setActionBusy(true);
    setError(null);
    setStatusMessage(null);

    const isSubDaily = queryWindow.data === "measurements" || queryWindow.data === "hours";
    if (editingId) {
      client
        .updateWorkspace(editingId, {
          name: wsName.trim(),
          description: wsDesc.trim() || null,
          notes: wsNotes.trim() || null,
          data_granularity: queryWindow.data,
          display_timezone: displayTimezone,
          source_mode: sourceMode,
        })
        .then(() => {
          setEditingId(null);
          setWsName("");
          setWsDesc("");
          setWsNotes("");
          setStatusMessage("Saved workspace configuration updated.");
          setActionBusy(false);
          loadWorkspacesAndRuns();
        })
        .catch((err: unknown) => {
          setError(
            err instanceof ApiClientError
              ? err
              : new ApiClientError(err instanceof Error ? err.message : "Update failed.")
          );
          setActionBusy(false);
        });
    } else if (selectedStation && selectedSensor) {
      client
        .createWorkspace({
          name: wsName.trim(),
          description: wsDesc.trim() || null,
          location_id: selectedStation.id,
          location_name: selectedStation.name,
          sensor_id: selectedSensor.id,
          parameter_name: selectedSensor.parameter_name,
          parameter_display_name: selectedSensor.parameter_display_name,
          units: selectedSensor.units,
          data_granularity: queryWindow.data,
          datetime_from_utc: isSubDaily ? toUtcIsoOrUndefined(queryWindow.datetimeFrom) : null,
          datetime_to_utc: isSubDaily ? toUtcIsoOrUndefined(queryWindow.datetimeTo) : null,
          date_from: !isSubDaily && queryWindow.dateFrom ? queryWindow.dateFrom : null,
          date_to: !isSubDaily && queryWindow.dateTo ? queryWindow.dateTo : null,
          display_timezone: displayTimezone,
          source_mode: sourceMode,
          notes: wsNotes.trim() || null,
        })
        .then(() => {
          setWsName("");
          setWsDesc("");
          setWsNotes("");
          setStatusMessage("Saved reproducible workspace configuration.");
          setActionBusy(false);
          loadWorkspacesAndRuns();
        })
        .catch((err: unknown) => {
          setError(
            err instanceof ApiClientError
              ? err
              : new ApiClientError(err instanceof Error ? err.message : "Save failed.")
          );
          setActionBusy(false);
        });
    }
  };

  const handleRestoreWorkspace = (ws: WorkspaceRecord) => {
    selectSensor(
      {
        id: ws.sensor_id,
        name: ws.parameter_name ?? `Sensor #${ws.sensor_id}`,
        parameter_id: null,
        parameter_name: ws.parameter_name ?? "unknown",
        parameter_display_name: ws.parameter_display_name,
        units: ws.units ?? "unknown",
        datetime_first_utc: null,
        datetime_last_utc: null,
        coverage: null,
        latest_value: null,
        latest_datetime_utc: null,
        summary: null,
      },
      {
        id: ws.location_id,
        name: ws.location_name ?? `Station #${ws.location_id}`,
        locality: null,
        timezone: ws.display_timezone,
        country: null,
        owner: null,
        provider: null,
        is_mobile: null,
        is_monitor: null,
        instruments: [],
        sensors: [],
        coordinates: null,
        bounds: null,
        distance_meters: null,
        datetime_first_utc: null,
        datetime_last_utc: null,
        freshness_seconds: null,
        license_ids: [],
      }
    );
    setDisplayTimezone(ws.display_timezone);
    setSourceMode(ws.source_mode);
    setQueryWindow((prev) => ({
      ...prev,
      data: ws.data_granularity,
      datetimeFrom: ws.datetime_from_utc ? ws.datetime_from_utc.slice(0, 16) : "",
      datetimeTo: ws.datetime_to_utc ? ws.datetime_to_utc.slice(0, 16) : "",
      dateFrom: ws.date_from ?? "",
      dateTo: ws.date_to ?? "",
    }));
    setStatusMessage(`Restored workspace "${ws.name}" into active workbench scope.`);
  };

  const handleRunWorkspace = (wsId: string) => {
    setActionBusy(true);
    setError(null);
    client
      .runWorkspace(wsId)
      .then((res) => {
        setSelectedRun(res.data);
        setStatusMessage(
          `Executed research run ${res.data.id.slice(0, 8)} (${res.data.status}, ${res.data.records_evaluated} records).`
        );
        setActionBusy(false);
        loadWorkspacesAndRuns();
      })
      .catch((err: unknown) => {
        setError(
          err instanceof ApiClientError
            ? err
            : new ApiClientError(err instanceof Error ? err.message : "Run execution failed.")
        );
        setActionBusy(false);
      });
  };

  const handleExecuteAdHocRun = () => {
    if (!selectedStation || !selectedSensor) return;
    setActionBusy(true);
    setError(null);
    const isSubDaily = queryWindow.data === "measurements" || queryWindow.data === "hours";
    client
      .executeRun({
        location_id: selectedStation.id,
        location_name: selectedStation.name,
        sensor_id: selectedSensor.id,
        parameter_name: selectedSensor.parameter_name,
        units: selectedSensor.units,
        data_granularity: queryWindow.data,
        datetime_from_utc: isSubDaily ? toUtcIsoOrUndefined(queryWindow.datetimeFrom) : null,
        datetime_to_utc: isSubDaily ? toUtcIsoOrUndefined(queryWindow.datetimeTo) : null,
        date_from: !isSubDaily && queryWindow.dateFrom ? queryWindow.dateFrom : null,
        date_to: !isSubDaily && queryWindow.dateTo ? queryWindow.dateTo : null,
        display_timezone: displayTimezone,
        source_mode: sourceMode,
        limit: queryWindow.limit,
      })
      .then((res) => {
        setSelectedRun(res.data);
        setStatusMessage(
          `Recorded ad-hoc run ${res.data.id.slice(0, 8)} (${res.data.status}, ${res.data.records_evaluated} records).`
        );
        setActionBusy(false);
        loadWorkspacesAndRuns();
      })
      .catch((err: unknown) => {
        setError(
          err instanceof ApiClientError
            ? err
            : new ApiClientError(err instanceof Error ? err.message : "Run execution failed.")
        );
        setActionBusy(false);
      });
  };

  const handleDeleteWorkspace = (wsId: string) => {
    setActionBusy(true);
    setError(null);
    client
      .deleteWorkspace(wsId)
      .then(() => {
        if (editingId === wsId) {
          setEditingId(null);
          setWsName("");
          setWsDesc("");
          setWsNotes("");
        }
        setStatusMessage("Workspace deleted (historical runs remain preserved).");
        setActionBusy(false);
        loadWorkspacesAndRuns();
      })
      .catch((err: unknown) => {
        setError(
          err instanceof ApiClientError
            ? err
            : new ApiClientError(err instanceof Error ? err.message : "Delete failed.")
        );
        setActionBusy(false);
      });
  };

  const handleCompareRuns = () => {
    if (!compareA || !compareB || compareA === compareB) return;
    setError(null);
    client
      .compareRuns(compareA, compareB)
      .then((res) => setComparison(res.data))
      .catch((err: unknown) => {
        setError(
          err instanceof ApiClientError
            ? err
            : new ApiClientError(err instanceof Error ? err.message : "Comparison failed.")
        );
      });
  };

  const handleExportCsv = (runId: string, dataset: ExportDatasetType) => {
    setError(null);
    client
      .downloadRunCsv(runId, dataset)
      .then(({ filename }) => setStatusMessage(`Downloaded CSV export: ${filename}`))
      .catch((err: unknown) => {
        setError(
          err instanceof ApiClientError
            ? err
            : new ApiClientError(err instanceof Error ? err.message : "CSV export failed.")
        );
      });
  };

  const handleExportPdf = (runId: string) => {
    setError(null);
    client
      .downloadRunPdf(runId)
      .then(({ filename }) => setStatusMessage(`Downloaded PDF research report: ${filename}`))
      .catch((err: unknown) => {
        setError(
          err instanceof ApiClientError
            ? err
            : new ApiClientError(err instanceof Error ? err.message : "PDF export failed.")
        );
      });
  };

  return (
    <div className="space-y-6">
      {statusMessage && (
        <div
          role="status"
          className="rounded-lg border border-greenlab/40 bg-greenlab/10 px-4 py-2.5 text-xs text-ink"
        >
          {statusMessage}
        </div>
      )}

      {error && (
        <ErrorBanner
          title="Workspace / Export Error"
          message={error.message}
          errorCode={error.errorCode}
          onRetry={() => loadWorkspacesAndRuns()}
        />
      )}

      {/* Save Current Configuration Form */}
      <section className="rounded-lg border border-borderline bg-panel p-5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="text-sm font-semibold text-ink">
              {editingId ? "Edit Saved Workspace Configuration" : "Save Reproducible Workspace"}
            </h2>
            <p className="text-xs text-muted">
              {selectedStation && selectedSensor
                ? `Active Target: ${selectedStation.name} · ${selectedSensor.parameter_name} (#${selectedSensor.id}) · ${queryWindow.data} · ${displayTimezone}`
                : "Select a station and sensor in Explore Stations to save a new configuration."}
            </p>
          </div>
          {selectedStation && selectedSensor && (
            <button
              type="button"
              disabled={actionBusy}
              onClick={handleExecuteAdHocRun}
              className="inline-flex items-center gap-1.5 rounded-md border border-greenlab/40 bg-greenlab/10 px-3 py-1.5 text-xs font-semibold text-greenlab transition hover:bg-greenlab/20 disabled:opacity-50"
            >
              <Play className="h-3.5 w-3.5" aria-hidden="true" />
              Run Current Scope Now
            </button>
          )}
        </div>

        <form onSubmit={handleSaveWorkspace} className="mt-4 grid gap-3 sm:grid-cols-3">
          <label className="flex flex-col gap-1 text-xs text-muted">
            <span>Workspace Name *</span>
            <input
              type="text"
              required
              minLength={2}
              value={wsName}
              onChange={(e) => setWsName(e.target.value)}
              placeholder="e.g., Pune PM2.5 Winter Audit"
              className="rounded border border-borderline bg-surface px-2.5 py-1.5 text-ink focus:border-cyanlab focus:outline-none"
            />
          </label>
          <label className="flex flex-col gap-1 text-xs text-muted">
            <span>Description</span>
            <input
              type="text"
              value={wsDesc}
              onChange={(e) => setWsDesc(e.target.value)}
              placeholder="Research hypothesis or station scope"
              className="rounded border border-borderline bg-surface px-2.5 py-1.5 text-ink focus:border-cyanlab focus:outline-none"
            />
          </label>
          <label className="flex flex-col gap-1 text-xs text-muted">
            <span>Methodological Notes</span>
            <input
              type="text"
              value={wsNotes}
              onChange={(e) => setWsNotes(e.target.value)}
              placeholder="Notes included in workspace ledger"
              className="rounded border border-borderline bg-surface px-2.5 py-1.5 text-ink focus:border-cyanlab focus:outline-none"
            />
          </label>

          <div className="flex flex-wrap items-center gap-2 sm:col-span-3">
            <button
              type="submit"
              disabled={actionBusy || (!editingId && (!selectedStation || !selectedSensor))}
              className="inline-flex items-center gap-1.5 rounded-md border border-cyanlab/40 bg-cyanlab/10 px-3.5 py-1.5 text-xs font-semibold text-cyanlab transition hover:bg-cyanlab/20 disabled:opacity-40"
            >
              <Plus className="h-3.5 w-3.5" aria-hidden="true" />
              {editingId ? "Save Changes" : "Save Workspace"}
            </button>
            {editingId && (
              <button
                type="button"
                onClick={() => {
                  setEditingId(null);
                  setWsName("");
                  setWsDesc("");
                  setWsNotes("");
                }}
                className="rounded border border-borderline bg-surface px-3 py-1.5 text-xs text-muted hover:text-ink"
              >
                Cancel Edit
              </button>
            )}
            {!selectedStation && (
              <button
                type="button"
                onClick={() => setActiveSection("explore")}
                className="text-xs font-medium text-cyanlab hover:underline"
              >
                Choose a Station First
              </button>
            )}
          </div>
        </form>
      </section>

      {loading ? (
        <LoadingSkeleton rows={4} label="Loading saved workspaces and research runs..." />
      ) : (
        <div className="grid gap-6 lg:grid-cols-12">
          {/* Saved Workspaces List */}
          <section className="rounded-lg border border-borderline bg-panel p-5 lg:col-span-5">
            <h2 className="mb-3 text-sm font-semibold text-ink">
              Saved Workspaces ({workspaces.length})
            </h2>
            {workspaces.length === 0 ? (
              <EmptyState
                title="No Saved Workspaces"
                description="Save a station/sensor configuration above to reproduce analyses consistently."
              />
            ) : (
              <div className="space-y-3">
                {workspaces.map((ws) => (
                  <div
                    key={ws.id}
                    className="rounded-md border border-borderline bg-surface p-3.5 text-xs"
                  >
                    <div className="flex items-start justify-between gap-2">
                      <div>
                        <div className="font-semibold text-ink">{ws.name}</div>
                        <div className="mt-0.5 font-mono text-[11px] text-cyanlab">
                          {ws.location_name ?? `Station #${ws.location_id}`} ·{" "}
                          {ws.parameter_name ?? `Sensor #${ws.sensor_id}`} ({ws.data_granularity})
                        </div>
                      </div>
                      <span className="font-mono text-[10px] text-muted">{ws.source_mode}</span>
                    </div>
                    {ws.description && <p className="mt-1.5 text-muted">{ws.description}</p>}
                    <div className="mt-3 flex flex-wrap gap-1.5">
                      <button
                        type="button"
                        disabled={actionBusy}
                        onClick={() => handleRunWorkspace(ws.id)}
                        className="inline-flex items-center gap-1 rounded border border-greenlab/40 bg-greenlab/10 px-2 py-1 text-[11px] font-semibold text-greenlab hover:bg-greenlab/20"
                      >
                        <Play className="h-3 w-3" /> Execute Run
                      </button>
                      <button
                        type="button"
                        onClick={() => handleRestoreWorkspace(ws)}
                        className="inline-flex items-center gap-1 rounded border border-cyanlab/40 bg-cyanlab/10 px-2 py-1 text-[11px] font-semibold text-cyanlab hover:bg-cyanlab/20"
                      >
                        <RotateCcw className="h-3 w-3" /> Restore
                      </button>
                      <button
                        type="button"
                        onClick={() => {
                          setEditingId(ws.id);
                          setWsName(ws.name);
                          setWsDesc(ws.description ?? "");
                          setWsNotes(ws.notes ?? "");
                        }}
                        className="rounded border border-borderline bg-panel px-2 py-1 text-[11px] text-ink hover:border-cyanlab"
                      >
                        Edit
                      </button>
                      <button
                        type="button"
                        onClick={() => handleDeleteWorkspace(ws.id)}
                        aria-label={`Delete workspace ${ws.name}`}
                        className="inline-flex items-center gap-1 rounded border border-rose-500/30 bg-rose-500/10 px-2 py-1 text-[11px] text-rose-400 hover:bg-rose-500/20"
                      >
                        <Trash2 className="h-3 w-3" /> Delete
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </section>

          {/* Research Run History */}
          <section className="rounded-lg border border-borderline bg-panel p-5 lg:col-span-7">
            <h2 className="mb-3 text-sm font-semibold text-ink">
              Research Run History ({runs.length})
            </h2>
            {runs.length === 0 ? (
              <EmptyState
                title="No Research Runs Recorded Yet"
                description="Execute a saved workspace or run the active sensor scope to create an immutable, exportable snapshot."
              />
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className="border-b border-borderline bg-surface/60 text-[11px] uppercase text-muted">
                    <tr>
                      <th className="px-3 py-2">Run</th>
                      <th className="px-3 py-2">Sensor / Source</th>
                      <th className="px-3 py-2">Records</th>
                      <th className="px-3 py-2">Quality</th>
                      <th className="px-3 py-2">Status</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-borderline">
                    {runs.map((r) => (
                      <tr
                        key={r.id}
                        onClick={() => setSelectedRun(r)}
                        className={`cursor-pointer transition hover:bg-surface/60 ${
                          selectedRun?.id === r.id ? "bg-cyanlab/10" : ""
                        }`}
                      >
                        <td className="px-3 py-2.5">
                          <div className="font-mono font-semibold text-ink">{r.id.slice(0, 8)}</div>
                          <div className="text-[11px] text-muted">
                            {formatTimestamp(r.executed_at_utc, displayTimezone)}
                          </div>
                        </td>
                        <td className="px-3 py-2.5">
                          <div className="font-medium text-ink">
                            {r.workspace_name_snapshot ?? `Sensor #${r.sensor_id}`}
                          </div>
                          <div className="font-mono text-[11px] text-muted">
                            {r.data_source_used ?? r.source_mode} · {r.data_granularity}
                          </div>
                        </td>
                        <td className="px-3 py-2.5 font-mono text-ink">{r.records_evaluated}</td>
                        <td className="px-3 py-2.5 font-mono text-cyanlab">
                          {r.quality_result
                            ? `${formatNumber(r.quality_result.overall_score, 1)}`
                            : "—"}
                        </td>
                        <td className="px-3 py-2.5">
                          <span
                            className={`rounded px-1.5 py-0.5 text-[10px] uppercase ${
                              r.status === "success"
                                ? "bg-greenlab/15 text-greenlab"
                                : r.status === "partial_success"
                                  ? "bg-amber-500/15 text-amber-400"
                                  : "bg-rose-500/15 text-rose-400"
                            }`}
                          >
                            {r.status}
                          </span>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>
        </div>
      )}

      {/* Selected Run Detail, Exports & AI-Ready Context */}
      {selectedRun && (
        <section className="space-y-5 rounded-lg border border-borderline bg-panel p-5">
          <div className="flex flex-wrap items-center justify-between gap-3 border-b border-borderline pb-4">
            <div>
              <div className="font-mono text-xs text-cyanlab">Run Snapshot #{selectedRun.id}</div>
              <h2 className="text-base font-semibold text-ink">
                {selectedRun.location_name ?? `Station #${selectedRun.location_id}`} · Sensor #
                {selectedRun.sensor_id} ({selectedRun.parameter_name ?? "unknown"})
              </h2>
            </div>

            <div className="flex flex-wrap gap-2">
              <button
                type="button"
                onClick={() => handleExportPdf(selectedRun.id)}
                className="inline-flex items-center gap-1.5 rounded-md border border-cyanlab/40 bg-cyanlab/10 px-3 py-1.5 text-xs font-semibold text-cyanlab hover:bg-cyanlab/20"
              >
                <FileText className="h-3.5 w-3.5" aria-hidden="true" />
                Download PDF Report
              </button>
              {(
                [
                  ["measurements", "CSV: Measurements"],
                  ["quality", "CSV: Quality"],
                  ["anomalies", "CSV: Anomalies"],
                  ["analytics", "CSV: Analytics"],
                  ["run_metadata", "CSV: Run Metadata"],
                ] as const
              ).map(([ds, label]) => (
                <button
                  key={ds}
                  type="button"
                  onClick={() => handleExportCsv(selectedRun.id, ds)}
                  className="inline-flex items-center gap-1 rounded border border-borderline bg-surface px-2.5 py-1.5 text-xs font-medium text-ink hover:border-cyanlab"
                >
                  <Download className="h-3 w-3 text-cyanlab" aria-hidden="true" />
                  {label}
                </button>
              ))}
            </div>
          </div>

          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <MetricCard
              label="Run Status"
              value={selectedRun.status.toUpperCase()}
              accent={selectedRun.status === "success" ? "green" : "amber"}
              subtitle={selectedRun.error_message ?? `Source used: ${selectedRun.data_source_used ?? "none"}`}
            />
            <MetricCard
              label="Quality Score"
              value={
                selectedRun.quality_result
                  ? `${formatNumber(selectedRun.quality_result.overall_score, 1)} / 100`
                  : "Unavailable"
              }
              accent="cyan"
              subtitle={
                selectedRun.quality_result
                  ? `Valid zeros: ${selectedRun.quality_result.counts.valid_zero_count}`
                  : "No quality snapshot"
              }
            />
            <MetricCard
              label="Statistical Flags"
              value={
                selectedRun.anomaly_result ? selectedRun.anomaly_result.anomalies.length : "Unavailable"
              }
              subtitle="Non-diagnostic flags"
            />
            <MetricCard
              label="Historical Mean"
              value={
                selectedRun.analytics_result?.distribution.mean !== null &&
                selectedRun.analytics_result?.distribution.mean !== undefined
                  ? formatNumber(selectedRun.analytics_result.distribution.mean, 2)
                  : "Unavailable"
              }
              unit={selectedRun.units ?? undefined}
              subtitle={`Trend: ${selectedRun.analytics_result?.trend.direction ?? "unavailable"}`}
            />
          </div>

          {/* AI-Ready Research Context Panel */}
          <div className="rounded-lg border border-borderline bg-surface p-4 text-xs">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2 font-semibold text-ink">
                <BotOff className="h-4 w-4 text-amber-400" aria-hidden="true" />
                <span>AI-Ready Research Context (Disabled by Default)</span>
              </div>
              {aiContext && (
                <span className="rounded border border-amber-500/40 bg-amber-500/10 px-2 py-0.5 font-mono text-[10px] uppercase text-amber-400">
                  Status: {aiContext.status} · Provider: {aiContext.provider}
                </span>
              )}
            </div>
            {aiContext ? (
              <div className="mt-2 space-y-2 text-muted">
                <p>{aiContext.caveat_notice}</p>
                <div className="grid gap-2 sm:grid-cols-3">
                  <div>
                    <strong className="text-ink">Data Sufficiency:</strong>{" "}
                    <span className="font-mono">
                      {aiContext.research_context.analysis_summary.data_sufficiency}
                    </span>
                  </div>
                  <div>
                    <strong className="text-ink">External Transmission:</strong>{" "}
                    <span className="font-mono">
                      {String(aiContext.research_context.ai_config.external_transmission_allowed)}
                    </span>
                  </div>
                  <div>
                    <strong className="text-ink">Ingestion Ref:</strong>{" "}
                    <span className="font-mono">
                      {aiContext.grounded_source_references.ingestion_run_id?.slice(0, 8) ?? "none"}
                    </span>
                  </div>
                </div>
              </div>
            ) : (
              <p className="mt-1.5 text-muted">Loading structured AI-ready research context...</p>
            )}
          </div>

          <ProvenancePanel provenance={selectedRun.provenance} timezone={displayTimezone} />
        </section>
      )}

      {/* Run Comparison Tool */}
      {runs.length >= 2 && (
        <section className="rounded-lg border border-borderline bg-panel p-5">
          <div className="flex flex-wrap items-end justify-between gap-3">
            <div className="flex flex-wrap items-end gap-3 text-xs">
              <label className="flex flex-col gap-1 text-muted">
                <span>Run A (Baseline)</span>
                <select
                  aria-label="Compare Run A"
                  value={compareA}
                  onChange={(e) => setCompareA(e.target.value)}
                  className="rounded border border-borderline bg-surface px-2.5 py-1.5 font-mono text-ink"
                >
                  {runs.map((r) => (
                    <option key={r.id} value={r.id}>
                      {r.id.slice(0, 8)} · {r.workspace_name_snapshot ?? `Sensor #${r.sensor_id}`} (
                      {r.display_timezone})
                    </option>
                  ))}
                </select>
              </label>
              <label className="flex flex-col gap-1 text-muted">
                <span>Run B (Comparison)</span>
                <select
                  aria-label="Compare Run B"
                  value={compareB}
                  onChange={(e) => setCompareB(e.target.value)}
                  className="rounded border border-borderline bg-surface px-2.5 py-1.5 font-mono text-ink"
                >
                  {runs.map((r) => (
                    <option key={r.id} value={r.id}>
                      {r.id.slice(0, 8)} · {r.workspace_name_snapshot ?? `Sensor #${r.sensor_id}`} (
                      {r.display_timezone})
                    </option>
                  ))}
                </select>
              </label>
            </div>
            <button
              type="button"
              disabled={!compareA || !compareB || compareA === compareB}
              onClick={handleCompareRuns}
              className="inline-flex items-center gap-1.5 rounded-md border border-cyanlab/40 bg-cyanlab/10 px-3 py-1.5 text-xs font-semibold text-cyanlab hover:bg-cyanlab/20 disabled:opacity-40"
            >
              <GitCompare className="h-3.5 w-3.5" aria-hidden="true" />
              Compare Runs
            </button>
          </div>

          {comparison && (
            <div className="mt-4 grid gap-4 md:grid-cols-2">
              <div className="rounded border border-borderline bg-surface p-3 text-xs">
                <div className="mb-2 font-semibold text-ink">
                  Configuration Differences ({comparison.configuration_differences.length})
                </div>
                {comparison.configuration_differences.length === 0 ? (
                  <p className="text-muted">Identical run configurations.</p>
                ) : (
                  <ul className="space-y-1.5">
                    {comparison.configuration_differences.map((d) => (
                      <li key={d.field} className="font-mono text-muted">
                        <strong className="text-ink">{d.field}:</strong>{" "}
                        {JSON.stringify(d.run_a_value)} → {JSON.stringify(d.run_b_value)}
                      </li>
                    ))}
                  </ul>
                )}
              </div>

              <div className="rounded border border-borderline bg-surface p-3 text-xs">
                <div className="mb-2 font-semibold text-ink">Metric Comparison (B − A)</div>
                <ul className="space-y-1.5">
                  {comparison.metric_differences.map((m) => (
                    <li key={m.field} className="flex justify-between font-mono text-muted">
                      <span className="text-ink">{m.field}</span>
                      <span>
                        {String(m.run_a_value ?? "—")} → {String(m.run_b_value ?? "—")}
                        {m.delta !== null ? ` (${m.delta >= 0 ? "+" : ""}${m.delta})` : ""}
                      </span>
                    </li>
                  ))}
                </ul>
              </div>
            </div>
          )}
        </section>
      )}
    </div>
  );
};
