import { Suspense, lazy } from "react";
import { BrowserRouter, Routes, Route, Navigate } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { TooltipProvider } from "@/components/ui/tooltip";
import { useAuthStore, type UserRole } from "@/stores/authStore";
import { AUTH_DISABLED } from "@/config";
import { Skeleton } from "@/components/ui/skeleton";

// Layout
const AppShell = lazy(() => import("@/components/layout/app-shell"));

// Auth pages (no sidebar)
const LoginPage = lazy(() => import("@/pages/auth/LoginPage"));
const RegisterPage = lazy(() => import("@/pages/auth/RegisterPage"));

// App pages (with sidebar)
const DashboardPage = lazy(() => import("@/pages/dashboard/DashboardPage"));
const StrategiesPage = lazy(() => import("@/pages/strategies/StrategiesPage"));
const StrategyDetailPage = lazy(
  () => import("@/pages/strategies/StrategyDetailPage"),
);
const TradingPage = lazy(() => import("@/pages/trading/TradingPage"));
const BrokersPage = lazy(() => import("@/pages/brokers/BrokersPage"));
const SimulationPage = lazy(
  () => import("@/pages/simulation/SimulationPage"),
);
const OrchestratorPage = lazy(
  () => import("@/pages/orchestrator/OrchestratorPage"),
);
const OptionsPage = lazy(() => import("@/pages/options/OptionsPage"));
const RiskPage = lazy(() => import("@/pages/risk/RiskPage"));
const AnalyticsPage = lazy(() => import("@/pages/analytics/AnalyticsPage"));
const MonteCarloPage = lazy(
  () => import("@/pages/montecarlo/MonteCarloPage"),
);
const ReportsPage = lazy(() => import("@/pages/reports/ReportsPage"));
const WalkForwardPage = lazy(
  () => import("@/pages/walkforward/WalkForwardPage"),
);
const AuditPage = lazy(() => import("@/pages/audit/AuditPage"));
const MlDashboardPage = lazy(() => import("@/pages/ml/MlDashboardPage"));
const JournalPage = lazy(() => import("@/pages/journal/JournalPage"));
const ChatPage = lazy(() => import("@/pages/chat/ChatPage"));
const IntelligenceCenterPage = lazy(
  () => import("@/pages/intelligence/IntelligenceCenterPage"),
);
const ExecutionQualityPage = lazy(
  () => import("@/pages/execution/ExecutionQualityPage"),
);
const CorrelationMatrixPage = lazy(
  () => import("@/pages/correlations/CorrelationMatrixPage"),
);
const TaxDashboardPage = lazy(
  () => import("@/pages/tax/TaxDashboardPage"),
);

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
                  path="trading"
                  element={
                    <RequireRole roles={["admin", "trader"]}>
                      <TradingPage />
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
                  path="simulation"
                  element={
                    <RequireRole roles={["admin", "trader"]}>
                      <SimulationPage />
                    </RequireRole>
                  }
                />
                <Route
                  path="orchestrator"
                  element={
                    <RequireRole roles={["admin"]}>
                      <OrchestratorPage />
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
                  path="risk"
                  element={
                    <RequireRole roles={["admin", "trader"]}>
                      <RiskPage />
                    </RequireRole>
                  }
                />
                <Route
                  path="analytics"
                  element={
                    <RequireRole roles={["admin", "trader"]}>
                      <AnalyticsPage />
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
                <Route
                  path="monte-carlo"
                  element={
                    <RequireRole roles={["admin", "trader"]}>
                      <MonteCarloPage />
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
                  path="walk-forward"
                  element={
                    <RequireRole roles={["admin", "trader"]}>
                      <WalkForwardPage />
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
                <Route
                  path="ml"
                  element={
                    <RequireRole roles={["admin", "trader"]}>
                      <MlDashboardPage />
                    </RequireRole>
                  }
                />
                <Route
                  path="chat"
                  element={
                    <RequireRole roles={["admin", "trader"]}>
                      <ChatPage />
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
                  path="execution"
                  element={
                    <RequireRole roles={["admin", "trader"]}>
                      <ExecutionQualityPage />
                    </RequireRole>
                  }
                />
                <Route
                  path="correlations"
                  element={
                    <RequireRole roles={["admin", "trader"]}>
                      <CorrelationMatrixPage />
                    </RequireRole>
                  }
                />
                <Route
                  path="tax"
                  element={
                    <RequireRole roles={["admin", "trader"]}>
                      <TaxDashboardPage />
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
