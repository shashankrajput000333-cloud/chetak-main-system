import { createBrowserRouter } from "react-router-dom";
import { lazy } from "react";
import { AppShell } from "@/components/layout/AppShell";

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

export const router = createBrowserRouter([
  {
    element: <AppShell />,
    children: [
      { index: true, element: <Dashboard /> },
      { path: "strategies", element: <Strategies /> },
      { path: "strategies/:id", element: <StrategyDetail /> },
      { path: "pipeline", element: <Pipeline /> },
      { path: "risk", element: <Risk /> },
      { path: "analytics", element: <Analytics /> },
      { path: "ml", element: <MLPipeline /> },
      { path: "simulation", element: <SimulationLab /> },
      { path: "backoffice", element: <BackOffice /> },
      { path: "brokers", element: <Brokers /> },
      { path: "builder", element: <StrategyBuilder /> },
      { path: "chat", element: <Chat /> },
      { path: "settings", element: <Settings /> },
      { path: "activity", element: <Activity /> },
    ],
  },
]);
