import { Suspense, lazy, useEffect, useState } from "react";
import { BrowserRouter, Routes, Route, Navigate } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { TooltipProvider } from "@/components/ui/tooltip";
import { useAuthStore, type UserRole } from "@/stores/authStore";
import { AUTH_DISABLED, API_BASE_URL } from "@/config";
import { Skeleton } from "@/components/ui/skeleton";

// Layout
const AppShell = lazy(() => import("@/components/layout/app-shell"));

// Auth pages (no sidebar)
const LoginPage = lazy(() => import("@/pages/auth/LoginPage"));
const RegisterPage = lazy(() => import("@/pages/auth/RegisterPage"));

// Zone 1: Monitor
const DashboardPage = lazy(() => import("@/pages/dashboard/DashboardPage"));
const StrategiesPage = lazy(() => import("@/pages/strategies/StrategiesPage"));
const StrategyDetailPage = lazy(
  () => import("@/pages/strategies/StrategyDetailPage"),
);
const MarketPulsePage = lazy(() => import("@/pages/market/MarketPulsePage"));
const TradingPage = lazy(() => import("@/pages/trading/TradingPage"));

// Zone 2: Performance
const AnalyticsPage = lazy(() => import("@/pages/analytics/AnalyticsPage"));
const ReportsPage = lazy(() => import("@/pages/reports/ReportsPage"));
const JournalPage = lazy(() => import("@/pages/journal/JournalPage"));

// Zone 3: Intelligence
const MlDashboardPage = lazy(() => import("@/pages/ml/MlDashboardPage"));
const AutonomousHubPage = lazy(
  () => import("@/pages/autonomous/AutonomousHubPage"),
);
const IntelligenceCenterPage = lazy(
  () => import("@/pages/intelligence/IntelligenceCenterPage"),
);
const SentimentPage = lazy(() => import("@/pages/sentiment/SentimentPage"));
const WalkForwardPage = lazy(
  () => import("@/pages/walkforward/WalkForwardPage"),
);
const MonteCarloPage = lazy(
  () => import("@/pages/montecarlo/MonteCarloPage"),
);

// Zone 4: System
const RiskPage = lazy(() => import("@/pages/risk/RiskPage"));
const SystemHealthPage = lazy(
  () => import("@/pages/system/SystemHealthPage"),
);
const OptionsPage = lazy(() => import("@/pages/options/OptionsPage"));
const BrokersPage = lazy(() => import("@/pages/brokers/BrokersPage"));
const AuditPage = lazy(() => import("@/pages/audit/AuditPage"));

// Zone 5: Simulate
const BacktestResultsPage = lazy(
  () => import("@/pages/backtest/BacktestResultsPage"),
);
const PortfolioBacktestPage = lazy(
  () => import("@/pages/backtest/PortfolioBacktestPage"),
);
const StressTestPage = lazy(
  () => import("@/pages/backtest/StressTestPage"),
);
const MlBacktestPage = lazy(
  () => import("@/pages/backtest/MlBacktestPage"),
);
const ScannerResultsPage = lazy(
  () => import("@/pages/scanner/ScannerResultsPage"),
);

// Always visible
const ChatPage = lazy(() => import("@/pages/chat/ChatPage"));

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      retry: 1,
      staleTime: 30_000,
      gcTime: 5 * 60 * 1000,
      refetchOnWindowFocus: false,
      refetchOnReconnect: "always",
    },
    mutations: {
      retry: 0,
    },
  },
});

/**
 * Auto-login when AUTH_DISABLED=true — obtains a real JWT from the backend
 * so API calls don't fail with 401. Uses admin/admin123 default credentials.
 */
function useAutoLogin() {
  const { isAuthenticated, login } = useAuthStore();
  const [ready, setReady] = useState(isAuthenticated || !AUTH_DISABLED);

  useEffect(() => {
    if (!AUTH_DISABLED || isAuthenticated) {
      setReady(true);
      return;
    }

    // Auto-login with default credentials
    fetch(`${API_BASE_URL}/auth/login`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ username: "admin", password: "admin123" }),
    })
      .then((res) => res.json())
      .then((data) => {
        if (data.access_token) {
          login(data.access_token, "admin", data.role ?? "admin");
        }
      })
      .catch(() => {
        // Backend might be down — proceed anyway, queries will fail gracefully
      })
      .finally(() => setReady(true));
  }, [isAuthenticated, login]);

  return ready;
}

function ProtectedRoute({ children }: { children: React.ReactNode }) {
  const isAuthenticated = useAuthStore((s) => s.isAuthenticated);
  // Skip auth gate when DISABLE_AUTH=true or in dev mode
  if (AUTH_DISABLED) return <>{children}</>;
  if (!isAuthenticated) return <Navigate to="/login" replace />;
  return <>{children}</>;
}

function PublicRoute({ children }: { children: React.ReactNode }) {
  const isAuthenticated = useAuthStore((s) => s.isAuthenticated);
  if (isAuthenticated) return <Navigate to="/" replace />;
  return <>{children}</>;
}

function RequireRole({
  children,
  roles,
}: {
  children: React.ReactNode;
  roles: UserRole[];
}) {
  const role = useAuthStore((s) => s.role);
  if (AUTH_DISABLED) return <>{children}</>;
  if (!roles.includes(role)) return <Navigate to="/" replace />;
  return <>{children}</>;
}

function PageLoading() {
  return (
    <div className="flex min-h-screen items-center justify-center bg-background">
      <div className="flex flex-col items-center gap-4">
        <Skeleton className="h-8 w-48" />
        <Skeleton className="h-4 w-32" />
      </div>
    </div>
  );
}

export default function App() {
  const autoLoginReady = useAutoLogin();

  if (!autoLoginReady) {
    return <PageLoading />;
  }

  return (
    <QueryClientProvider client={queryClient}>
      <TooltipProvider delayDuration={300}>
        <BrowserRouter>
          <Suspense fallback={<PageLoading />}>
            <Routes>
              {/* Public auth routes — no sidebar */}
              <Route
                path="/login"
                element={
                  <PublicRoute>
                    <LoginPage />
                  </PublicRoute>
                }
              />
              <Route
                path="/register"
                element={
                  <PublicRoute>
                    <RegisterPage />
                  </PublicRoute>
                }
              />

              {/* Protected app routes — with sidebar shell */}
              <Route
                element={
                  <ProtectedRoute>
                    <AppShell />
                  </ProtectedRoute>
                }
              >
                {/* Zone 1: Monitor */}
                <Route index element={<DashboardPage />} />
                <Route
                  path="strategies"
                  element={
                    <RequireRole roles={["admin", "trader"]}>
                      <StrategiesPage />
                    </RequireRole>
                  }
                />
                <Route
                  path="strategies/:id"
                  element={
                    <RequireRole roles={["admin", "trader"]}>
                      <StrategyDetailPage />
                    </RequireRole>
                  }
                />
                <Route
                  path="market"
                  element={
                    <RequireRole roles={["admin", "trader"]}>
                      <MarketPulsePage />
                    </RequireRole>
                  }
                />
                <Route
                  path="trading"
                  element={
                    <RequireRole roles={["admin", "trader"]}>
                      <TradingPage />
                    </RequireRole>
                  }
                />

                {/* Zone 2: Performance */}
                <Route
                  path="analytics"
                  element={
                    <RequireRole roles={["admin", "trader"]}>
                      <AnalyticsPage />
                    </RequireRole>
                  }
                />
                <Route
                  path="reports"
                  element={
                    <RequireRole roles={["admin"]}>
                      <ReportsPage />
                    </RequireRole>
                  }
                />
                <Route
                  path="journal"
                  element={
                    <RequireRole roles={["admin", "trader"]}>
                      <JournalPage />
                    </RequireRole>
                  }
                />

                {/* Zone 3: Intelligence */}
                <Route
                  path="ml"
                  element={
                    <RequireRole roles={["admin", "trader"]}>
                      <MlDashboardPage />
                    </RequireRole>
                  }
                />
                <Route
                  path="autonomous"
                  element={
                    <RequireRole roles={["admin", "trader"]}>
                      <AutonomousHubPage />
                    </RequireRole>
                  }
                />
                <Route
                  path="intelligence"
                  element={
                    <RequireRole roles={["admin", "trader"]}>
                      <IntelligenceCenterPage />
                    </RequireRole>
                  }
                />
                <Route
                  path="sentiment"
                  element={
                    <RequireRole roles={["admin", "trader"]}>
                      <SentimentPage />
                    </RequireRole>
                  }
                />
                <Route
                  path="walk-forward"
                  element={
                    <RequireRole roles={["admin", "trader"]}>
                      <WalkForwardPage />
                    </RequireRole>
                  }
                />
                <Route
                  path="monte-carlo"
                  element={
                    <RequireRole roles={["admin", "trader"]}>
                      <MonteCarloPage />
                    </RequireRole>
                  }
                />

                {/* Zone 4: System */}
                <Route
                  path="risk"
                  element={
                    <RequireRole roles={["admin", "trader"]}>
                      <RiskPage />
                    </RequireRole>
                  }
                />
                <Route
                  path="system"
                  element={
                    <RequireRole roles={["admin", "trader"]}>
                      <SystemHealthPage />
                    </RequireRole>
                  }
                />
                <Route
                  path="options"
                  element={
                    <RequireRole roles={["admin", "trader"]}>
                      <OptionsPage />
                    </RequireRole>
                  }
                />
                <Route
                  path="brokers"
                  element={
                    <RequireRole roles={["admin"]}>
                      <BrokersPage />
                    </RequireRole>
                  }
                />
                <Route
                  path="audit"
                  element={
                    <RequireRole roles={["admin"]}>
                      <AuditPage />
                    </RequireRole>
                  }
                />

                {/* Zone 5: Simulate */}
                <Route
                  path="backtest"
                  element={
                    <RequireRole roles={["admin", "trader"]}>
                      <BacktestResultsPage />
                    </RequireRole>
                  }
                />
                <Route
                  path="backtest/portfolio"
                  element={
                    <RequireRole roles={["admin", "trader"]}>
                      <PortfolioBacktestPage />
                    </RequireRole>
                  }
                />
                <Route
                  path="backtest/stress"
                  element={
                    <RequireRole roles={["admin", "trader"]}>
                      <StressTestPage />
                    </RequireRole>
                  }
                />
                <Route
                  path="backtest/ml"
                  element={
                    <RequireRole roles={["admin", "trader"]}>
                      <MlBacktestPage />
                    </RequireRole>
                  }
                />
                <Route
                  path="scanner"
                  element={
                    <RequireRole roles={["admin", "trader"]}>
                      <ScannerResultsPage />
                    </RequireRole>
                  }
                />

                {/* Always visible */}
                <Route
                  path="chat"
                  element={
                    <RequireRole roles={["admin", "trader"]}>
                      <ChatPage />
                    </RequireRole>
                  }
                />
              </Route>

              {/* Catch-all */}
              <Route path="*" element={<Navigate to="/" replace />} />
            </Routes>
          </Suspense>
        </BrowserRouter>
      </TooltipProvider>
    </QueryClientProvider>
  );
}
