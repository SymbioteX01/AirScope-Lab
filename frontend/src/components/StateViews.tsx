import React from "react";
import { AlertTriangle, Database, RefreshCw } from "lucide-react";

export const LoadingSkeleton: React.FC<{ rows?: number; label?: string }> = ({
  rows = 3,
  label = "Loading scientific data...",
}) => (
  <div
    className="rounded-lg border border-borderline bg-panel p-5"
    role="status"
    aria-live="polite"
  >
    <div className="mb-4 flex items-center gap-2 text-xs font-medium uppercase tracking-wider text-muted">
      <span className="inline-block h-2 w-2 animate-pulse rounded-full bg-cyanlab" />
      <span>{label}</span>
    </div>
    <div className="space-y-3">
      {Array.from({ length: rows }).map((_, i) => (
        <div
          key={i}
          className="h-9 animate-pulse rounded bg-surface"
          style={{ width: `${Math.max(55, 100 - i * 12)}%` }}
        />
      ))}
    </div>
  </div>
);

export const EmptyState: React.FC<{
  title: string;
  description: string;
  actionLabel?: string;
  onAction?: () => void;
}> = ({ title, description, actionLabel, onAction }) => (
  <div className="flex flex-col items-start justify-between gap-4 rounded-lg border border-borderline bg-panel p-6 sm:flex-row sm:items-center">
    <div className="flex items-start gap-3">
      <div className="mt-0.5 rounded-md border border-borderline bg-surface p-2 text-cyanlab">
        <Database className="h-4 w-4" aria-hidden="true" />
      </div>
      <div>
        <h3 className="text-sm font-semibold text-ink">{title}</h3>
        <p className="mt-1 max-w-2xl text-sm text-muted">{description}</p>
      </div>
    </div>
    {actionLabel && onAction && (
      <button
        type="button"
        onClick={onAction}
        className="shrink-0 rounded-md border border-cyanlab/40 bg-cyanlab/10 px-3.5 py-2 text-xs font-semibold text-cyanlab transition hover:bg-cyanlab/20 focus:outline-none focus:ring-2 focus:ring-cyanlab"
      >
        {actionLabel}
      </button>
    )}
  </div>
);

export const ErrorBanner: React.FC<{
  title?: string;
  message: string;
  errorCode?: string;
  onRetry?: () => void;
}> = ({ title = "Request Failed", message, errorCode, onRetry }) => (
  <div
    className="flex flex-col justify-between gap-4 rounded-lg border border-rose-500/40 bg-rose-500/10 p-4 sm:flex-row sm:items-center"
    role="alert"
  >
    <div className="flex items-start gap-3">
      <AlertTriangle className="mt-0.5 h-5 w-5 shrink-0 text-rose-400" aria-hidden="true" />
      <div>
        <div className="flex flex-wrap items-center gap-2">
          <h3 className="text-sm font-semibold text-ink">{title}</h3>
          {errorCode && (
            <span className="rounded border border-rose-500/30 bg-rose-500/10 px-1.5 py-0.5 font-mono text-[11px] text-rose-300">
              {errorCode}
            </span>
          )}
        </div>
        <p className="mt-1 text-sm text-muted">{message}</p>
      </div>
    </div>
    {onRetry && (
      <button
        type="button"
        onClick={onRetry}
        className="inline-flex shrink-0 items-center gap-1.5 rounded-md border border-borderline bg-panel px-3 py-1.5 text-xs font-medium text-ink transition hover:border-cyanlab focus:outline-none focus:ring-2 focus:ring-cyanlab"
      >
        <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
        Retry
      </button>
    )}
  </div>
);
