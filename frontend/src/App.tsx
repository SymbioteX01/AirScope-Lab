import React, { Suspense, lazy } from "react";
import { MotionConfig } from "framer-motion";
import { AirScopeApiClient } from "./api/client";
import type { NavSection } from "./api/types";
import { AppShell } from "./components/AppShell";
import { LoadingSkeleton } from "./components/StateViews";
import { WorkbenchProvider, useWorkbench } from "./context/WorkbenchContext";

const OverviewView = lazy(() =>
  import("./views/OverviewView").then((m) => ({ default: m.OverviewView }))
);
const ExploreStationsView = lazy(() =>
  import("./views/ExploreStationsView").then((m) => ({ default: m.ExploreStationsView }))
);
const SensorWorkbenchView = lazy(() =>
  import("./views/SensorWorkbenchView").then((m) => ({ default: m.SensorWorkbenchView }))
);
const DataQualityView = lazy(() =>
  import("./views/DataQualityView").then((m) => ({ default: m.DataQualityView }))
);
const AnomalyAnalysisView = lazy(() =>
  import("./views/AnomalyAnalysisView").then((m) => ({ default: m.AnomalyAnalysisView }))
);
const HistoricalAnalyticsView = lazy(() =>
  import("./views/HistoricalAnalyticsView").then((m) => ({ default: m.HistoricalAnalyticsView }))
);
const ResearchWorkspaceView = lazy(() =>
  import("./views/ResearchWorkspaceView").then((m) => ({ default: m.ResearchWorkspaceView }))
);
const AboutMethodologyView = lazy(() =>
  import("./views/AboutMethodologyView").then((m) => ({ default: m.AboutMethodologyView }))
);

const ActiveSectionRouter: React.FC = () => {
  const { activeSection } = useWorkbench();

  switch (activeSection) {
    case "overview":
      return <OverviewView />;
    case "explore":
      return <ExploreStationsView />;
    case "workbench":
      return <SensorWorkbenchView />;
    case "quality":
      return <DataQualityView />;
    case "anomalies":
      return <AnomalyAnalysisView />;
    case "analytics":
      return <HistoricalAnalyticsView />;
    case "workspace":
      return <ResearchWorkspaceView />;
    case "methodology":
      return <AboutMethodologyView />;
  }
};

export const App: React.FC<{
  client?: AirScopeApiClient;
  initialSection?: NavSection;
}> = ({ client, initialSection = "overview" }) => (
  <MotionConfig reducedMotion="user">
    <WorkbenchProvider client={client} initialSection={initialSection}>
      <AppShell>
        <Suspense fallback={<LoadingSkeleton rows={4} label="Loading workbench module..." />}>
          <ActiveSectionRouter />
        </Suspense>
      </AppShell>
    </WorkbenchProvider>
  </MotionConfig>
);

export default App;
