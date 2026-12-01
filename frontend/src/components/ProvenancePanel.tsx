import React from "react";
import { ShieldCheck } from "lucide-react";
import type { DisplayTimezone, ProvenanceMetadata } from "../api/types";
import { formatTimestamp } from "../utils/format";

export const ProvenancePanel: React.FC<{
  provenance: ProvenanceMetadata | null;
  timezone: DisplayTimezone;
}> = ({ provenance, timezone }) => {
  if (!provenance) {
    return (
      <div className="rounded-lg border border-borderline bg-panel p-4 text-xs text-muted">
        <div className="flex items-center gap-2 font-semibold text-ink">
          <ShieldCheck className="h-4 w-4 text-cyanlab" aria-hidden="true" />
          <span>Data Provenance & Attribution</span>
        </div>
        <p className="mt-1.5">
          Data served from local SQLite/PostgreSQL persisted store or awaiting a live OpenAQ query.
          All original provider licenses and attribution notices remain preserved in ingestion runs.
        </p>
      </div>
    );
  }

  return (
    <section
      aria-label="Data Provenance and Licensing"
      className="rounded-lg border border-borderline bg-panel p-4"
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2 text-sm font-semibold text-ink">
          <ShieldCheck className="h-4 w-4 text-greenlab" aria-hidden="true" />
          <span>Provenance & License Metadata</span>
        </div>
        <div className="flex flex-wrap items-center gap-2 font-mono text-[11px] text-muted">
          <span className="rounded border border-borderline bg-surface px-2 py-0.5">
            {provenance.source_platform} ({provenance.sdk_name} v{provenance.sdk_version})
          </span>
          <span className="rounded border border-borderline bg-surface px-2 py-0.5">
            {provenance.cache_hit ? "CACHE HIT" : "UPSTREAM FETCH"}
          </span>
          {provenance.rate_limit?.upstream_remaining !== undefined &&
            provenance.rate_limit?.upstream_remaining !== null && (
              <span className="rounded border border-borderline bg-surface px-2 py-0.5">
                Quota remaining: {provenance.rate_limit.upstream_remaining}/
                {provenance.rate_limit.upstream_limit ?? "?"}
              </span>
            )}
        </div>
      </div>

      <div className="mt-3 grid gap-2 text-xs text-muted sm:grid-cols-2">
        <div>
          <span className="font-medium text-ink">Retrieved:</span>{" "}
          <span className="font-mono">{formatTimestamp(provenance.retrieved_at_utc, timezone)}</span>
        </div>
        <div>
          <span className="font-medium text-ink">Endpoint:</span>{" "}
          <span className="font-mono">{provenance.endpoint}</span> (pages:{" "}
          {provenance.pages_fetched})
        </div>
      </div>

      {provenance.licenses.length > 0 && (
        <div className="mt-3 flex flex-wrap gap-2">
          {provenance.licenses.map((lic) => (
            <div
              key={lic.id}
              className="rounded border border-borderline bg-surface px-2.5 py-1.5 text-xs"
            >
              <span className="font-semibold text-ink">{lic.name}</span>{" "}
              <span className="text-muted">
                · Attribution: {lic.attribution_required ? "Required" : "Optional"} · Commercial:{" "}
                {lic.commercial_use_allowed ? "Allowed" : "Restricted/Unknown"}
              </span>
            </div>
          ))}
        </div>
      )}

      <p className="mt-3 border-t border-borderline pt-2.5 text-[11px] leading-relaxed text-muted">
        {provenance.non_affiliation_notice} {provenance.attribution_notice}
      </p>
    </section>
  );
};
