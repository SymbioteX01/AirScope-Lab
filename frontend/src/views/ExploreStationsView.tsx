import React, { useCallback, useEffect, useMemo, useState } from "react";
import { ChevronLeft, ChevronRight, MapPin, Search } from "lucide-react";
import { ApiClientError, isAbortError } from "../api/client";
import type { IndiaPreset, NormalizedLocation, PaginationMeta, ProvenanceMetadata } from "../api/types";
import { ProvenancePanel } from "../components/ProvenancePanel";
import { EmptyState, ErrorBanner, LoadingSkeleton } from "../components/StateViews";
import { useWorkbench } from "../context/WorkbenchContext";
import { formatDurationSeconds, formatTimestamp } from "../utils/format";

export const ExploreStationsView: React.FC = () => {
  const {
    client,
    selectedStation,
    selectStation,
    selectSensor,
    setActiveSection,
    displayTimezone,
  } = useWorkbench();

  const [preset, setPreset] = useState<IndiaPreset | "custom_iso">("pune");
  const [isoCode, setIsoCode] = useState("IN");
  const [monitorOnly, setMonitorOnly] = useState<boolean | undefined>(undefined);
  const [page, setPage] = useState(1);
  const [limit] = useState(25);
  const [searchQuery, setSearchQuery] = useState("");

  const [locations, setLocations] = useState<NormalizedLocation[]>([]);
  const [meta, setMeta] = useState<PaginationMeta | null>(null);
  const [provenance, setProvenance] = useState<ProvenanceMetadata | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<ApiClientError | null>(null);

  const [inspectedStation, setInspectedStation] = useState<NormalizedLocation | null>(
    selectedStation
  );

  const fetchLocations = useCallback(
    (signal?: AbortSignal) => {
      setLoading(true);
      setError(null);
      client
        .listLocations(
          {
            preset: preset === "custom_iso" ? undefined : preset,
            iso: preset === "custom_iso" ? isoCode.toUpperCase() : undefined,
            monitor: monitorOnly,
            page,
            limit,
          },
          signal
        )
        .then((res) => {
          setLocations(res.data);
          setMeta(res.meta);
          setProvenance(res.provenance);
          if (res.data.length > 0) {
            setInspectedStation((prev) => prev ?? res.data[0]);
          }
          setLoading(false);
        })
        .catch((err: unknown) => {
          if (isAbortError(err)) return;
          setError(
            err instanceof ApiClientError
              ? err
              : new ApiClientError(err instanceof Error ? err.message : "Failed to load stations.")
          );
          setLoading(false);
        });
    },
    [client, preset, isoCode, monitorOnly, page, limit]
  );

  useEffect(() => {
    const controller = new AbortController();
    fetchLocations(controller.signal);
    return () => controller.abort();
  }, [fetchLocations]);

  const filteredLocations = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    if (!q) return locations;
    return locations.filter((loc) => {
      const hay = [
        loc.name,
        loc.locality ?? "",
        loc.provider?.name ?? "",
        loc.owner?.name ?? "",
        ...loc.sensors.map((s) => `${s.parameter_name} ${s.parameter_display_name ?? ""}`),
      ]
        .join(" ")
        .toLowerCase();
      return hay.includes(q);
    });
  }, [locations, searchQuery]);

  return (
    <div className="space-y-6">
      {/* Filter Toolbar */}
      <section className="rounded-lg border border-borderline bg-panel p-4">
        <div className="flex flex-col gap-4 lg:flex-row lg:items-end lg:justify-between">
          <div className="flex flex-wrap items-center gap-2">
            {(
              [
                { id: "pune", label: "Pune (25km)" },
                { id: "maharashtra", label: "Maharashtra" },
                { id: "india", label: "India (IN)" },
                { id: "custom_iso", label: "Custom ISO" },
              ] as const
            ).map((item) => (
              <button
                key={item.id}
                type="button"
                onClick={() => {
                  setPreset(item.id);
                  setPage(1);
                }}
                className={`rounded-md border px-3 py-1.5 text-xs font-semibold transition focus:outline-none focus:ring-2 focus:ring-cyanlab ${
                  preset === item.id
                    ? "border-cyanlab bg-cyanlab/15 text-cyanlab"
                    : "border-borderline bg-surface text-muted hover:text-ink"
                }`}
              >
                {item.label}
              </button>
            ))}

            {preset === "custom_iso" && (
              <label className="flex items-center gap-1.5 text-xs text-muted">
                <span>ISO:</span>
                <input
                  type="text"
                  maxLength={2}
                  value={isoCode}
                  onChange={(e) => {
                    setIsoCode(e.target.value.toUpperCase());
                    setPage(1);
                  }}
                  aria-label="2-letter ISO country code"
                  className="w-16 rounded border border-borderline bg-surface px-2 py-1 font-mono text-xs uppercase text-ink focus:border-cyanlab focus:outline-none"
                />
              </label>
            )}

            <select
              aria-label="Filter by station type"
              value={monitorOnly === undefined ? "all" : monitorOnly ? "monitor" : "sensor"}
              onChange={(e) => {
                const v = e.target.value;
                setMonitorOnly(v === "all" ? undefined : v === "monitor");
                setPage(1);
              }}
              className="rounded-md border border-borderline bg-surface px-2.5 py-1.5 text-xs text-ink focus:border-cyanlab focus:outline-none"
            >
              <option value="all">All Station Types</option>
              <option value="monitor">Reference Monitors Only</option>
              <option value="sensor">Air Sensors Only</option>
            </select>
          </div>

          <div className="relative w-full lg:w-72">
            <Search
              className="pointer-events-none absolute left-2.5 top-2.5 h-3.5 w-3.5 text-muted"
              aria-hidden="true"
            />
            <input
              type="search"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="Filter fetched stations, provider, pollutant..."
              aria-label="Filter fetched stations"
              className="w-full rounded-md border border-borderline bg-surface py-1.5 pl-8 pr-3 text-xs text-ink placeholder:text-muted focus:border-cyanlab focus:outline-none"
            />
          </div>
        </div>
      </section>

      {error && (
        <ErrorBanner
          title="Station Discovery Failed"
          message={error.message}
          errorCode={error.errorCode}
          onRetry={() => fetchLocations()}
        />
      )}

      {loading ? (
        <LoadingSkeleton rows={6} label="Querying OpenAQ v3 locations..." />
      ) : filteredLocations.length === 0 ? (
        <EmptyState
          title="No Stations Matched"
          description="No stations matched the active geographic preset or filter criteria. OpenAQ coverage varies across regions; try switching from Pune to Maharashtra or clearing your text filter."
          actionLabel="Switch to Maharashtra"
          onAction={() => {
            setPreset("maharashtra");
            setSearchQuery("");
            setPage(1);
          }}
        />
      ) : (
        <div className="grid gap-6 lg:grid-cols-12">
          {/* Station Table */}
          <div className="overflow-hidden rounded-lg border border-borderline bg-panel lg:col-span-7">
            <div className="flex items-center justify-between border-b border-borderline px-4 py-3 text-xs text-muted">
              <span>
                Showing <strong className="text-ink">{filteredLocations.length}</strong> station(s)
                {meta?.found !== null && meta?.found !== undefined ? ` (found: ${meta.found})` : ""}
              </span>
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  disabled={page <= 1}
                  onClick={() => setPage((p) => Math.max(1, p - 1))}
                  className="inline-flex items-center gap-1 rounded border border-borderline bg-surface px-2 py-1 text-xs disabled:opacity-40"
                >
                  <ChevronLeft className="h-3.5 w-3.5" /> Prev
                </button>
                <span className="font-mono">Page {page}</span>
                <button
                  type="button"
                  disabled={locations.length < limit}
                  onClick={() => setPage((p) => p + 1)}
                  className="inline-flex items-center gap-1 rounded border border-borderline bg-surface px-2 py-1 text-xs disabled:opacity-40"
                >
                  Next <ChevronRight className="h-3.5 w-3.5" />
                </button>
              </div>
            </div>

            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-borderline bg-surface/60 text-[11px] uppercase tracking-wider text-muted">
                  <tr>
                    <th className="px-4 py-2.5">Station</th>
                    <th className="px-4 py-2.5">Provider</th>
                    <th className="px-4 py-2.5">Sensors</th>
                    <th className="px-4 py-2.5">Freshness</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-borderline">
                  {filteredLocations.map((loc) => {
                    const isFocused = inspectedStation?.id === loc.id;
                    return (
                      <tr
                        key={loc.id}
                        onClick={() => setInspectedStation(loc)}
                        className={`cursor-pointer transition hover:bg-surface/60 ${
                          isFocused ? "bg-cyanlab/10" : ""
                        }`}
                      >
                        <td className="px-4 py-3">
                          <div className="font-semibold text-ink">{loc.name}</div>
                          <div className="mt-0.5 font-mono text-[11px] text-muted">
                            #{loc.id} · {loc.locality ?? "Locality unavailable"}
                          </div>
                        </td>
                        <td className="px-4 py-3 text-muted">
                          {loc.provider?.name ?? "Unavailable"}
                        </td>
                        <td className="px-4 py-3 font-mono text-ink">{loc.sensors.length}</td>
                        <td className="px-4 py-3 font-mono text-muted">
                          {formatDurationSeconds(loc.freshness_seconds)}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </div>

          {/* Station Detail Inspector */}
          <div className="rounded-lg border border-borderline bg-panel p-5 lg:col-span-5">
            {!inspectedStation ? (
              <p className="text-sm text-muted">
                Select any station row to inspect coordinates, provider metadata, freshness, and
                available pollutant sensors.
              </p>
            ) : (
              <div className="space-y-4">
                <div>
                  <div className="flex items-start justify-between gap-2">
                    <h2 className="text-base font-semibold text-ink">{inspectedStation.name}</h2>
                    <span className="rounded border border-borderline bg-surface px-2 py-0.5 font-mono text-[11px] text-cyanlab">
                      ID #{inspectedStation.id}
                    </span>
                  </div>
                  <p className="mt-1 text-xs text-muted">
                    {inspectedStation.locality ?? "Locality unavailable"} ·{" "}
                    {inspectedStation.country?.name ?? "Country unavailable"} · TZ:{" "}
                    {inspectedStation.timezone ?? "Unavailable"}
                  </p>
                </div>

                <dl className="grid grid-cols-2 gap-3 rounded-md border border-borderline bg-surface p-3 text-xs">
                  <div>
                    <dt className="text-muted">Provider / Owner</dt>
                    <dd className="mt-0.5 font-medium text-ink">
                      {inspectedStation.provider?.name ?? "Unavailable"} /{" "}
                      {inspectedStation.owner?.name ?? "Unavailable"}
                    </dd>
                  </div>
                  <div>
                    <dt className="text-muted">Instrument Class</dt>
                    <dd className="mt-0.5 font-medium text-ink">
                      {inspectedStation.is_monitor === true
                        ? "Reference Monitor"
                        : inspectedStation.is_monitor === false
                          ? "Air Sensor"
                          : "Unavailable"}
                    </dd>
                  </div>
                  <div>
                    <dt className="text-muted">Coordinates (WGS84)</dt>
                    <dd className="mt-0.5 flex items-center gap-1 font-mono text-ink">
                      <MapPin className="h-3 w-3 text-cyanlab" aria-hidden="true" />
                      {inspectedStation.coordinates
                        ? `${inspectedStation.coordinates.latitude.toFixed(4)}, ${inspectedStation.coordinates.longitude.toFixed(4)}`
                        : "Unavailable"}
                    </dd>
                  </div>
                  <div>
                    <dt className="text-muted">Last Reported</dt>
                    <dd className="mt-0.5 font-mono text-ink">
                      {formatTimestamp(inspectedStation.datetime_last_utc, displayTimezone)}
                    </dd>
                  </div>
                </dl>

                <div>
                  <h3 className="mb-2 text-xs font-semibold uppercase tracking-wider text-muted">
                    Available Sensors ({inspectedStation.sensors.length})
                  </h3>
                  {inspectedStation.sensors.length === 0 ? (
                    <p className="text-xs text-muted">No sensor channels listed for this location.</p>
                  ) : (
                    <div className="space-y-2">
                      {inspectedStation.sensors.map((sensor) => (
                        <div
                          key={sensor.id}
                          className="flex items-center justify-between rounded-md border border-borderline bg-surface px-3 py-2 text-xs"
                        >
                          <div>
                            <div className="font-semibold text-ink">
                              {sensor.parameter_display_name ?? sensor.parameter_name}{" "}
                              <span className="font-mono text-muted">({sensor.units})</span>
                            </div>
                            <div className="font-mono text-[11px] text-muted">
                              Sensor #{sensor.id}
                            </div>
                          </div>
                          <button
                            type="button"
                            onClick={() => {
                              selectStation(inspectedStation);
                              selectSensor(sensor, inspectedStation);
                              setActiveSection("workbench");
                            }}
                            className="rounded border border-cyanlab/40 bg-cyanlab/10 px-2.5 py-1 text-[11px] font-semibold text-cyanlab transition hover:bg-cyanlab/20 focus:outline-none focus:ring-2 focus:ring-cyanlab"
                          >
                            Open Workbench
                          </button>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              </div>
            )}
          </div>
        </div>
      )}

      <ProvenancePanel provenance={provenance} timezone={displayTimezone} />
    </div>
  );
};
