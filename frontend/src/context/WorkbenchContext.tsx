import React, { createContext, useCallback, useContext, useEffect, useRef, useState } from "react";
import { AirScopeApiClient, apiClient as defaultApiClient, isAbortError } from "../api/client";
import type {
  DataSourceMode,
  DisplayTimezone,
  HealthStatus,
  MeasurementGranularity,
  NavSection,
  NormalizedLocation,
  NormalizedSensorSummary,
} from "../api/types";

export interface QueryWindowState {
  data: MeasurementGranularity;
  datetimeFrom: string;
  datetimeTo: string;
  dateFrom: string;
  dateTo: string;
  limit: number;
}

interface WorkbenchContextValue {
  client: AirScopeApiClient;
  activeSection: NavSection;
  setActiveSection: (section: NavSection) => void;
  theme: "dark" | "light";
  toggleTheme: () => void;
  health: HealthStatus | null;
  healthLoading: boolean;
  healthError: string | null;
  refreshHealth: () => void;
  selectedStation: NormalizedLocation | null;
  selectedSensor: NormalizedSensorSummary | null;
  selectStation: (station: NormalizedLocation | null) => void;
  selectSensor: (sensor: NormalizedSensorSummary | null, station?: NormalizedLocation | null) => void;
  displayTimezone: DisplayTimezone;
  setDisplayTimezone: (tz: DisplayTimezone) => void;
  sourceMode: DataSourceMode;
  setSourceMode: (mode: DataSourceMode) => void;
  queryWindow: QueryWindowState;
  setQueryWindow: React.Dispatch<React.SetStateAction<QueryWindowState>>;
}

const WorkbenchContext = createContext<WorkbenchContextValue | null>(null);

export const WorkbenchProvider: React.FC<{
  children: React.ReactNode;
  client?: AirScopeApiClient;
  initialSection?: NavSection;
}> = ({ children, client = defaultApiClient, initialSection = "overview" }) => {
  const [activeSection, setActiveSection] = useState<NavSection>(initialSection);
  const [theme, setTheme] = useState<"dark" | "light">(() => {
    try {
      const saved = localStorage.getItem("airscope_theme");
      return saved === "light" ? "light" : "dark";
    } catch {
      return "dark";
    }
  });

  const [health, setHealth] = useState<HealthStatus | null>(null);
  const [healthLoading, setHealthLoading] = useState<boolean>(true);
  const [healthError, setHealthError] = useState<string | null>(null);

  const [selectedStation, setSelectedStation] = useState<NormalizedLocation | null>(null);
  const [selectedSensor, setSelectedSensor] = useState<NormalizedSensorSummary | null>(null);
  const [displayTimezone, setDisplayTimezone] = useState<DisplayTimezone>("Asia/Kolkata");
  const [sourceMode, setSourceMode] = useState<DataSourceMode>("auto");
  const [queryWindow, setQueryWindow] = useState<QueryWindowState>({
    data: "hours",
    datetimeFrom: "",
    datetimeTo: "",
    dateFrom: "",
    dateTo: "",
    limit: 200,
  });

  const healthAbortRef = useRef<AbortController | null>(null);

  useEffect(() => {
    const root = document.documentElement;
    if (theme === "dark") {
      root.classList.add("dark");
    } else {
      root.classList.remove("dark");
    }
    try {
      localStorage.setItem("airscope_theme", theme);
    } catch {
      // Ignore storage errors in restricted environments
    }
  }, [theme]);

  const toggleTheme = useCallback(() => {
    setTheme((prev) => (prev === "dark" ? "light" : "dark"));
  }, []);

  const refreshHealth = useCallback(() => {
    healthAbortRef.current?.abort();
    const controller = new AbortController();
    healthAbortRef.current = controller;
    setHealthLoading(true);
    setHealthError(null);

    client
      .getHealth(controller.signal)
      .then((res) => {
        setHealth(res.data);
        setHealthLoading(false);
      })
      .catch((err: unknown) => {
        if (isAbortError(err)) return;
        const message = err instanceof Error ? err.message : "Backend health check failed.";
        setHealth(null);
        setHealthError(message);
        setHealthLoading(false);
      });
  }, [client]);

  useEffect(() => {
    refreshHealth();
    return () => {
      healthAbortRef.current?.abort();
    };
  }, [refreshHealth]);

  const selectStation = useCallback((station: NormalizedLocation | null) => {
    setSelectedStation(station);
    if (station && station.sensors.length > 0) {
      setSelectedSensor(station.sensors[0]);
    } else {
      setSelectedSensor(null);
    }
  }, []);

  const selectSensor = useCallback(
    (sensor: NormalizedSensorSummary | null, station?: NormalizedLocation | null) => {
      if (station !== undefined) {
        setSelectedStation(station);
      }
      setSelectedSensor(sensor);
    },
    []
  );

  return (
    <WorkbenchContext.Provider
      value={{
        client,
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
        selectStation,
        selectSensor,
        displayTimezone,
        setDisplayTimezone,
        sourceMode,
        setSourceMode,
        queryWindow,
        setQueryWindow,
      }}
    >
      {children}
    </WorkbenchContext.Provider>
  );
};

export function useWorkbench(): WorkbenchContextValue {
  const ctx = useContext(WorkbenchContext);
  if (!ctx) {
    throw new Error("useWorkbench must be used inside WorkbenchProvider");
  }
  return ctx;
}
