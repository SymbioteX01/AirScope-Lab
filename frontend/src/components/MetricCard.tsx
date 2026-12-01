import React from "react";

interface MetricCardProps {
  label: string;
  value: string | number;
  unit?: string;
  subtitle?: string;
  accent?: "cyan" | "green" | "amber" | "rose" | "neutral";
}

const ACCENT_MAP = {
  cyan: "text-cyanlab",
  green: "text-greenlab",
  amber: "text-amber-400",
  rose: "text-rose-400",
  neutral: "text-ink",
};

export const MetricCard: React.FC<MetricCardProps> = ({
  label,
  value,
  unit,
  subtitle,
  accent = "neutral",
}) => (
  <div className="rounded-lg border border-borderline bg-panel p-4">
    <div className="text-[11px] font-semibold uppercase tracking-wider text-muted">{label}</div>
    <div className="mt-2 flex items-baseline gap-1.5">
      <span className={`font-mono text-2xl font-semibold tabular-nums ${ACCENT_MAP[accent]}`}>
        {value}
      </span>
      {unit && <span className="font-mono text-xs text-muted">{unit}</span>}
    </div>
    {subtitle && <div className="mt-1.5 text-xs text-muted">{subtitle}</div>}
  </div>
);
