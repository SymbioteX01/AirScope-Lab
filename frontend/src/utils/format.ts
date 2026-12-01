import type { DisplayTimezone } from "../api/types";

export function formatTimestamp(iso: string | null | undefined, tz: DisplayTimezone = "Asia/Kolkata"): string {
  if (!iso) return "Unavailable";
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return iso;
  try {
    return new Intl.DateTimeFormat("en-IN", {
      timeZone: tz,
      year: "numeric",
      month: "short",
      day: "2-digit",
      hour: "2-digit",
      minute: "2-digit",
      hour12: false,
    }).format(date) + (tz === "Asia/Kolkata" ? " IST" : " UTC");
  } catch {
    return iso;
  }
}

export function formatDurationSeconds(seconds: number | null | undefined): string {
  if (seconds === null || seconds === undefined || Number.isNaN(seconds)) {
    return "Unavailable";
  }
  if (seconds < 60) return `${Math.round(seconds)}s`;
  if (seconds < 3600) return `${Math.round(seconds / 60)}m`;
  if (seconds < 86400) return `${(seconds / 3600).toFixed(1)}h`;
  return `${(seconds / 86400).toFixed(1)}d`;
}

export function formatNumber(val: number | null | undefined, digits = 2): string {
  if (val === null || val === undefined || Number.isNaN(val)) return "—";
  return val.toFixed(digits);
}

export function defaultWindowDates(daysBack = 7): {
  dateFrom: string;
  dateTo: string;
  datetimeFrom: string;
  datetimeTo: string;
} {
  const end = new Date();
  const start = new Date(end.getTime() - daysBack * 86400 * 1000);
  return {
    dateFrom: start.toISOString().slice(0, 10),
    dateTo: end.toISOString().slice(0, 10),
    datetimeFrom: start.toISOString().slice(0, 16),
    datetimeTo: end.toISOString().slice(0, 16),
  };
}

export function toUtcIsoOrUndefined(datetimeLocalOrIso: string): string | undefined {
  const trimmed = datetimeLocalOrIso.trim();
  if (!trimmed) return undefined;
  const parsed = new Date(trimmed);
  if (Number.isNaN(parsed.getTime())) return undefined;
  return parsed.toISOString();
}
