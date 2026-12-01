import React from "react";
import { ShieldCheck } from "lucide-react";

export const AboutMethodologyView: React.FC = () => (
  <div className="space-y-6">
    <section className="rounded-lg border border-borderline bg-panel p-6">
      <div className="flex items-center gap-2 text-base font-semibold text-ink">
        <ShieldCheck className="h-5 w-5 text-cyanlab" aria-hidden="true" />
        <h1>About AirScope Lab & Scientific Methodology</h1>
      </div>
      <p className="mt-2 text-sm leading-relaxed text-muted">
        AirScope Lab is an independent open-source environmental data-quality, statistical auditing,
        and reproducible research workbench built by <strong>SymbioteX01</strong>. It is{" "}
        <strong>not</strong> affiliated with, sponsored by, or endorsed by OpenAQ, CPCB, or MPCB.
      </p>
    </section>

    <div className="grid gap-6 md:grid-cols-2">
      <section className="rounded-lg border border-borderline bg-panel p-5">
        <h2 className="text-sm font-semibold text-ink">1. Missing Data vs. Valid Zero Readings</h2>
        <p className="mt-2 text-xs leading-relaxed text-muted">
          Explicit <code className="font-mono text-cyanlab">0.0</code> observations are preserved as
          valid measurements (<code className="font-mono">is_zero=true, is_missing=false</code>) and
          count toward observed coverage. Missing or <code className="font-mono">NaN</code>{" "}
          observations and absent time intervals increment missingness without silent interpolation
          or zero substitution.
        </p>
      </section>

      <section className="rounded-lg border border-borderline bg-panel p-5">
        <h2 className="text-sm font-semibold text-ink">2. Weighted Data Quality Score</h2>
        <p className="mt-2 text-xs leading-relaxed text-muted">
          Quality scores combine five transparent dimensions: Completeness (0.35), Temporal
          Regularity (0.20), Uniqueness (0.15), Validity (0.20), and Consistency & Freshness
          (0.10). Thresholds are configurable operational heuristics, not regulatory sufficiency
          rules.
        </p>
      </section>

      <section className="rounded-lg border border-borderline bg-panel p-5">
        <h2 className="text-sm font-semibold text-ink">3. Statistical Anomaly Screening</h2>
        <p className="mt-2 text-xs leading-relaxed text-muted">
          AirScope Lab screens series using Tukey IQR, classical Z-score, Iglewicz-Hoaglin Modified
          Z-score (MAD), and centered rolling deviation. All flags are labeled{" "}
          <code className="font-mono text-amber-400">statistical_flag_requires_investigation</code>{" "}
          and never automatically indicate sensor failure or medical risk.
        </p>
      </section>

      <section className="rounded-lg border border-borderline bg-panel p-5">
        <h2 className="text-sm font-semibold text-ink">4. India-First Research & Attribution</h2>
        <p className="mt-2 text-xs leading-relaxed text-muted">
          Initial discovery focuses on Pune, Maharashtra, and India where OpenAQ v3 data exists.
          AirScope Lab surfaces actual station availability and freshness, never manufactures
          missing values, and never fabricates official CPCB AQI scores. All OpenAQ API keys stay
          strictly on the FastAPI backend.
        </p>
      </section>
    </div>
  </div>
);
