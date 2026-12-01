import "@testing-library/jest-dom/vitest";
import { cleanup, configure } from "@testing-library/react";
import { afterEach } from "vitest";

// Pre-warm lazy route modules in the test environment so React.lazy resolves deterministically
// within Testing Library's async wait windows without changing production code splitting.
import "../views/OverviewView";
import "../views/ExploreStationsView";
import "../views/SensorWorkbenchView";
import "../views/DataQualityView";
import "../views/AnomalyAnalysisView";
import "../views/HistoricalAnalyticsView";
import "../views/ResearchWorkspaceView";
import "../views/AboutMethodologyView";

configure({ asyncUtilTimeout: 3000 });

afterEach(() => {
  cleanup();
});

// Minimal ResizeObserver polyfill for Recharts ResponsiveContainer in jsdom
class ResizeObserverStub {
  observe() {}
  unobserve() {}
  disconnect() {}
}

if (typeof window !== "undefined" && !("ResizeObserver" in window)) {
  (window as unknown as { ResizeObserver: typeof ResizeObserverStub }).ResizeObserver =
    ResizeObserverStub;
}
