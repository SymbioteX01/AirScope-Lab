import React, { useState } from "react";
import { AnimatePresence, motion } from "framer-motion";
import {
  Activity,
  AlertOctagon,
  BookOpen,
  Compass,
  FlaskConical,
  FolderKanban,
  LayoutDashboard,
  Menu,
  Moon,
  RefreshCw,
  ShieldAlert,
  Sun,
  TrendingUp,
  X,
} from "lucide-react";
import type { NavSection } from "../api/types";
import { useWorkbench } from "../context/WorkbenchContext";

interface NavItem {
  id: NavSection;
  label: string;
  icon: React.ComponentType<{ className?: string }>;
}

const NAV_ITEMS: NavItem[] = [
  { id: "overview", label: "Overview", icon: LayoutDashboard },
  { id: "explore", label: "Explore Stations", icon: Compass },
  { id: "workbench", label: "Sensor Workbench", icon: FlaskConical },
  { id: "quality", label: "Data Quality", icon: ShieldAlert },
  { id: "anomalies", label: "Anomaly Analysis", icon: AlertOctagon },
  { id: "analytics", label: "Historical Analytics", icon: TrendingUp },
  { id: "workspace", label: "Research Workspace", icon: FolderKanban },
  { id: "methodology", label: "About & Methodology", icon: BookOpen },
];

export const AppShell: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const {
    activeSection,
    setActiveSection,
    theme,
    toggleTheme,
    health,
    healthLoading,
    healthError,
    refreshHealth,
    selectedStation,
    selectedSensor,
    displayTimezone,
    setDisplayTimezone,
  } = useWorkbench();

  const [mobileNavOpen, setMobileNavOpen] = useState(false);

  const handleSelectNav = (id: NavSection) => {
    setActiveSection(id);
    setMobileNavOpen(false);
  };

  const renderNavList = () => (
    <nav aria-label="Primary workbench navigation" className="space-y-1">
      {NAV_ITEMS.map((item) => {
        const Icon = item.icon;
        const active = activeSection === item.id;
        return (
          <button
            key={item.id}
            type="button"
            onClick={() => handleSelectNav(item.id)}
            aria-current={active ? "page" : undefined}
            className={`flex w-full items-center gap-2.5 rounded-md px-3 py-2 text-left text-sm font-medium transition focus:outline-none focus:ring-2 focus:ring-cyanlab ${
              active
                ? "border border-cyanlab/35 bg-cyanlab/10 text-cyanlab"
                : "border border-transparent text-muted hover:bg-surface hover:text-ink"
            }`}
          >
            <Icon className="h-4 w-4 shrink-0" aria-hidden="true" />
            <span className="truncate">{item.label}</span>
          </button>
        );
      })}
    </nav>
  );

  return (
    <div className="min-h-screen bg-canvas text-ink">
      <div className="flex min-h-screen">
        {/* Desktop Sidebar */}
        <aside className="hidden w-64 shrink-0 flex-col border-r border-borderline bg-panel lg:flex">
          <div className="border-b border-borderline px-5 py-4">
            <div className="flex items-center gap-2.5">
              <div className="flex h-8 w-8 items-center justify-center rounded-md border border-cyanlab/40 bg-cyanlab/10 text-cyanlab">
                <Activity className="h-4 w-4" aria-hidden="true" />
              </div>
              <div>
                <div className="text-sm font-semibold tracking-tight text-ink">AirScope Lab</div>
                <div className="font-mono text-[10px] uppercase tracking-wider text-muted">
                  OpenAQ Research v0.5
                </div>
              </div>
            </div>
          </div>

          <div className="flex-1 overflow-y-auto px-3 py-4">{renderNavList()}</div>

          <div className="border-t border-borderline p-4 text-xs">
            <div className="font-semibold uppercase tracking-wider text-muted">Active Scope</div>
            {selectedStation ? (
              <div className="mt-1.5 space-y-1">
                <div className="truncate font-medium text-ink" title={selectedStation.name}>
                  {selectedStation.name}
                </div>
                <div className="font-mono text-[11px] text-cyanlab">
                  {selectedSensor
                    ? `${selectedSensor.parameter_name} (#${selectedSensor.id})`
                    : "No sensor selected"}
                </div>
              </div>
            ) : (
              <div className="mt-1.5 text-muted">
                No station selected.{" "}
                <button
                  type="button"
                  onClick={() => handleSelectNav("explore")}
                  className="font-medium text-cyanlab underline-offset-2 hover:underline"
                >
                  Explore India
                </button>
              </div>
            )}
          </div>
        </aside>

        {/* Mobile Drawer */}
        <AnimatePresence>
          {mobileNavOpen && (
            <div className="fixed inset-0 z-40 flex lg:hidden">
              <div
                className="fixed inset-0 bg-black/60"
                aria-hidden="true"
                onClick={() => setMobileNavOpen(false)}
              />
              <motion.aside
                initial={{ x: -260 }}
                animate={{ x: 0 }}
                exit={{ x: -260 }}
                transition={{ duration: 0.18 }}
                aria-label="Mobile navigation drawer"
                className="relative z-50 flex w-64 flex-col border-r border-borderline bg-panel p-4"
              >
                <div className="mb-4 flex items-center justify-between border-b border-borderline pb-3">
                  <span className="text-sm font-semibold text-ink">AirScope Lab</span>
                  <button
                    type="button"
                    aria-label="Close navigation menu"
                    onClick={() => setMobileNavOpen(false)}
                    className="rounded p-1 text-muted hover:bg-surface hover:text-ink"
                  >
                    <X className="h-4 w-4" />
                  </button>
                </div>
                {renderNavList()}
              </motion.aside>
            </div>
          )}
        </AnimatePresence>

        {/* Main Content Column */}
        <div className="flex min-w-0 flex-1 flex-col">
          <header className="sci-grid-bg sticky top-0 z-30 border-b border-borderline bg-panel/95 backdrop-blur-sm">
            <div className="flex flex-wrap items-center justify-between gap-3 px-4 py-3 sm:px-6">
              <div className="flex items-center gap-3">
                <button
                  type="button"
                  aria-label="Open navigation menu"
                  onClick={() => setMobileNavOpen(true)}
                  className="rounded-md border border-borderline bg-surface p-2 text-ink lg:hidden"
                >
                  <Menu className="h-4 w-4" />
                </button>
                <div className="min-w-0">
                  <div className="text-xs font-medium uppercase tracking-wider text-muted">
                    {NAV_ITEMS.find((n) => n.id === activeSection)?.label}
                  </div>
                  <div className="truncate text-sm font-semibold text-ink">
                    {selectedStation
                      ? `${selectedStation.name}${selectedSensor ? ` · ${selectedSensor.parameter_display_name ?? selectedSensor.parameter_name} (${selectedSensor.units})` : ""}`
                      : "India Environmental Data-Quality Workbench"}
                  </div>
                </div>
              </div>

              <div className="flex flex-wrap items-center gap-2">
                {/* Backend connection status badge */}
                <button
                  type="button"
                  onClick={refreshHealth}
                  title="Refresh backend connection status"
                  className={`inline-flex items-center gap-1.5 rounded-md border px-2.5 py-1.5 font-mono text-xs transition focus:outline-none focus:ring-2 focus:ring-cyanlab ${
                    healthError
                      ? "border-rose-500/40 bg-rose-500/10 text-rose-400"
                      : health?.openaq_configured
                        ? "border-greenlab/40 bg-greenlab/10 text-greenlab"
                        : "border-amber-500/40 bg-amber-500/10 text-amber-400"
                  }`}
                >
                  <span
                    className={`h-2 w-2 rounded-full ${
                      healthLoading
                        ? "animate-pulse bg-cyanlab"
                        : healthError
                          ? "bg-rose-400"
                          : health?.openaq_configured
                            ? "bg-greenlab"
                            : "bg-amber-400"
                    }`}
                  />
                  <span>
                    {healthLoading
                      ? "Checking API"
                      : healthError
                        ? "Backend Offline"
                        : health?.openaq_configured
                          ? "API Connected"
                          : "API Key Unset"}
                  </span>
                  <RefreshCw className="h-3 w-3 opacity-70" aria-hidden="true" />
                </button>

                {/* Timezone quick toggle */}
                <button
                  type="button"
                  onClick={() =>
                    setDisplayTimezone(displayTimezone === "Asia/Kolkata" ? "UTC" : "Asia/Kolkata")
                  }
                  className="rounded-md border border-borderline bg-surface px-2.5 py-1.5 font-mono text-xs font-medium text-ink transition hover:border-cyanlab focus:outline-none focus:ring-2 focus:ring-cyanlab"
                  title="Toggle display timezone between IST (Asia/Kolkata) and UTC"
                >
                  TZ: {displayTimezone === "Asia/Kolkata" ? "IST (+05:30)" : "UTC"}
                </button>

                {/* Theme toggle */}
                <button
                  type="button"
                  onClick={toggleTheme}
                  aria-label={`Switch to ${theme === "dark" ? "light" : "dark"} theme`}
                  className="rounded-md border border-borderline bg-surface p-1.5 text-ink transition hover:border-cyanlab focus:outline-none focus:ring-2 focus:ring-cyanlab"
                >
                  {theme === "dark" ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
                </button>
              </div>
            </div>
          </header>

          <main className="mx-auto w-full max-w-7xl flex-1 px-4 py-6 sm:px-6">{children}</main>

          <footer className="border-t border-borderline bg-panel px-4 py-3 text-[11px] text-muted sm:px-6">
            <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-2">
              <span>
                AirScope Lab · Independent research workbench by SymbioteX01 · Not affiliated with
                OpenAQ, CPCB, or MPCB.
              </span>
              <span className="font-mono">
                {health ? `Backend v${health.version} · SDK ${health.openaq_sdk_version}` : "Local"}
              </span>
            </div>
          </footer>
        </div>
      </div>
    </div>
  );
};
