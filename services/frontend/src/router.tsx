import { createBrowserRouter } from "react-router-dom";
import { lazy } from "react";
import { AppShell } from "@/components/layout/AppShell";
import { ErrorBoundary } from "@/components/feedback/error-boundary";
import { PageErrorFallback } from "@/components/feedback/PageErrorFallback";

const Dashboard = lazy(() => import("@/pages/Dashboard"));
const Strategies = lazy(() => import("@/pages/Strategies"));
const StrategyDetail = lazy(() => import("@/pages/StrategyDetail"));
const Pipeline = lazy(() => import("@/pages/Pipeline"));
const Risk = lazy(() => import("@/pages/Risk"));
const Analytics = lazy(() => import("@/pages/Analytics"));
const MLPipeline = lazy(() => import("@/pages/MLPipeline"));
const SimulationLab = lazy(() => import("@/pages/SimulationLab"));
const BackOffice = lazy(() => import("@/pages/BackOffice"));
const Brokers = lazy(() => import("@/pages/Brokers"));
const StrategyBuilder = lazy(() => import("@/pages/StrategyBuilder"));
const Chat = lazy(() => import("@/pages/Chat"));
const Settings = lazy(() => import("@/pages/Settings"));
const Activity = lazy(() => import("@/pages/Activity"));

/**
 * Per-page ErrorBoundary wrapper.
 * Each page gets its own boundary so one page crash doesn't take down the shell.
 * The AppShell also has a top-level ErrorBoundary as a safety net.
 */
function withPageBoundary(element: React.ReactNode, pageName: string) {
  return (
    <ErrorBoundary fallback={<PageErrorFallback pageName={pageName} />}>
      {element}
    </ErrorBoundary>
  );
}

export const router = createBrowserRouter([
  {
    element: <AppShell />,
    children: [
      { index: true, element: withPageBoundary(<Dashboard />, "Dashboard") },
      { path: "strategies", element: withPageBoundary(<Strategies />, "Strategies") },
      { path: "strategies/:id", element: withPageBoundary(<StrategyDetail />, "Strategy Detail") },
      { path: "pipeline", element: withPageBoundary(<Pipeline />, "Pipeline") },
      { path: "risk", element: withPageBoundary(<Risk />, "Risk") },
      { path: "analytics", element: withPageBoundary(<Analytics />, "Analytics") },
      { path: "ml", element: withPageBoundary(<MLPipeline />, "ML Pipeline") },
      { path: "simulation", element: withPageBoundary(<SimulationLab />, "Simulation Lab") },
      { path: "backoffice", element: withPageBoundary(<BackOffice />, "Back Office") },
      { path: "brokers", element: withPageBoundary(<Brokers />, "Brokers") },
      { path: "builder", element: withPageBoundary(<StrategyBuilder />, "Strategy Builder") },
      { path: "chat", element: withPageBoundary(<Chat />, "AI Chat") },
      { path: "settings", element: withPageBoundary(<Settings />, "Settings") },
      { path: "activity", element: withPageBoundary(<Activity />, "Activity") },
    ],
  },
]);
