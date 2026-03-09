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
// Placeholder for future pages
const PlaceholderPage = lazy(() => import("@/features/placeholder-page"));

const PAGE_MAP: Record<string, React.LazyExoticComponent<React.ComponentType<{ params?: Record<string, unknown> }>>> = {
  [TabType.Dashboard]: DashboardPage,
  [TabType.Activity]: ActivityPage,
  [TabType.Strategies]: StrategiesPage,
  [TabType.StrategyDetail]: StrategyDetailPage,
  [TabType.Risk]: RiskPage,
  [TabType.Analytics]: AnalyticsPage,
  [TabType.Journal]: JournalPage,
};

function getPageComponent(type: TabType) {
  return PAGE_MAP[type] ?? PlaceholderPage;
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
