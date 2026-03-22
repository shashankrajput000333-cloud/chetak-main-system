import { lazy, Suspense } from "react";
import { useTabsStore } from "@/stores/tabs.store";
import { TabType } from "@/lib/constants";
import { useWebSocket } from "@/hooks/use-websocket";
import { useKeyboardShortcut } from "@/hooks/use-keyboard-shortcut";
import { TabBar } from "./tab-bar";
import { StatusBar } from "./status-bar";
import { KillSwitchBanner } from "./kill-switch-banner";
import { ErrorBoundary } from "@/components/feedback/error-boundary";
import { LoadingSkeleton } from "@/components/feedback/loading-skeleton";
import { Toaster } from "@/components/ui/sonner";

// Lazy-load pages
const DashboardPage = lazy(() => import("@/features/dashboard/dashboard-page"));
const ActivityPage = lazy(() => import("@/features/activity/activity-page"));
const StrategiesPage = lazy(() => import("@/features/strategies/strategies-page"));
const StrategyDetailPage = lazy(() => import("@/features/strategies/strategy-detail-page"));
const RiskPage = lazy(() => import("@/features/risk/risk-page"));
const AnalyticsPage = lazy(() => import("@/features/analytics/analytics-page"));
const JournalPage = lazy(() => import("@/features/journal/journal-page"));
const OrchestratorPage = lazy(() => import("@/features/orchestrator/orchestrator-page"));
const SimulationPage = lazy(() => import("@/features/simulation/simulation-page"));
const SettingsPage = lazy(() => import("@/features/settings/settings-page"));
const BrokersPage = lazy(() => import("@/features/brokers/brokers-page"));
const AuditPage = lazy(() => import("@/features/audit/audit-page"));
const ReportsPage = lazy(() => import("@/features/reports/reports-page"));
const OptionsPage = lazy(() => import("@/features/options/options-page"));
const MonteCarloPage = lazy(() => import("@/features/monte-carlo/monte-carlo-page"));
const WalkForwardPage = lazy(() => import("@/features/walk-forward/walk-forward-page"));
const MLPage = lazy(() => import("@/features/ml/ml-page"));
const IntelligencePage = lazy(() => import("@/features/intelligence/intelligence-page"));
const ChatPage = lazy(() => import("@/features/chat/chat-page"));
const AlphaPyramidPage = lazy(() => import("@/features/alpha-pyramid/alpha-pyramid-page"));

const PAGE_MAP: Record<string, React.LazyExoticComponent<React.ComponentType<{ params?: Record<string, unknown> }>>> = {
  [TabType.Dashboard]: DashboardPage,
  [TabType.Activity]: ActivityPage,
  [TabType.Strategies]: StrategiesPage,
  [TabType.StrategyDetail]: StrategyDetailPage,
  [TabType.Risk]: RiskPage,
  [TabType.Analytics]: AnalyticsPage,
  [TabType.Journal]: JournalPage,
  [TabType.Orchestrator]: OrchestratorPage,
  [TabType.Simulation]: SimulationPage,
  [TabType.Settings]: SettingsPage,
  [TabType.Brokers]: BrokersPage,
  [TabType.Audit]: AuditPage,
  [TabType.Reports]: ReportsPage,
  [TabType.Options]: OptionsPage,
  [TabType.MonteCarlo]: MonteCarloPage,
  [TabType.WalkForward]: WalkForwardPage,
  [TabType.ML]: MLPage,
  [TabType.Intelligence]: IntelligencePage,
  [TabType.Chat]: ChatPage,
  [TabType.AlphaPyramid]: AlphaPyramidPage,
};

function getPageComponent(type: TabType) {
  return PAGE_MAP[type] ?? DashboardPage;
}

export function AppShell() {
  const tabs = useTabsStore((s) => s.tabs);
  const activeTabId = useTabsStore((s) => s.activeTabId);
  const setActiveTab = useTabsStore((s) => s.setActiveTab);
  const closeTab = useTabsStore((s) => s.closeTab);

  // Connect WebSocket
  useWebSocket();

  // Keyboard shortcuts: Ctrl+1-9 for tab positions, Ctrl+W to close
  useKeyboardShortcut({ key: "w", ctrl: true }, () => closeTab(activeTabId));
  useKeyboardShortcut({ key: "1", ctrl: true }, () => tabs[0] && setActiveTab(tabs[0].id));
  useKeyboardShortcut({ key: "2", ctrl: true }, () => tabs[1] && setActiveTab(tabs[1].id));
  useKeyboardShortcut({ key: "3", ctrl: true }, () => tabs[2] && setActiveTab(tabs[2].id));
  useKeyboardShortcut({ key: "4", ctrl: true }, () => tabs[3] && setActiveTab(tabs[3].id));
  useKeyboardShortcut({ key: "5", ctrl: true }, () => tabs[4] && setActiveTab(tabs[4].id));

  return (
    <div className="flex flex-col h-screen bg-[var(--color-background)]">
      <KillSwitchBanner />
      <TabBar />
      <main className="flex-1 overflow-hidden relative">
        {tabs.map((tab) => {
          const PageComponent = getPageComponent(tab.type);
          return (
            <div
              key={tab.id}
              className="absolute inset-0 overflow-auto"
              style={{ display: tab.id === activeTabId ? "block" : "none" }}
            >
              <ErrorBoundary>
                <Suspense fallback={<LoadingSkeleton rows={8} />}>
                  <PageComponent params={tab.params} />
                </Suspense>
              </ErrorBoundary>
            </div>
          );
        })}
      </main>
      <StatusBar />
      <Toaster position="bottom-right" richColors />
    </div>
  );
}
