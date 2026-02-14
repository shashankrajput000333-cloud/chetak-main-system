import { Outlet, useLocation, useNavigate } from "react-router-dom";
import { Sidebar } from "@/components/ui";
import {
  LayoutDashboard,
  LineChart,
  ArrowRightLeft,
  Plug,
  FlaskConical,
  Radio,
  LogOut,
} from "lucide-react";
import { useAuthStore } from "@/stores/authStore";
import { ConnectionStatus } from "@/components/feedback/ConnectionStatus";
import { ErrorBoundary } from "@/components/feedback/ErrorBoundary";

const NAV_ITEMS = [
  { icon: <LayoutDashboard />, label: "Dashboard", path: "/" },
  { icon: <LineChart />, label: "Strategies", path: "/strategies" },
  { icon: <ArrowRightLeft />, label: "Trading", path: "/trading" },
  { icon: <Plug />, label: "Brokers", path: "/brokers" },
  { icon: <FlaskConical />, label: "Simulation", path: "/simulation" },
  { icon: <Radio />, label: "Orchestrator", path: "/orchestrator" },
];

export default function AppShell() {
  const location = useLocation();
  const navigate = useNavigate();
  const logout = useAuthStore((s) => s.logout);
  const username = useAuthStore((s) => s.username);

  return (
    <div className="flex min-h-screen bg-surface-900">
      {/* Sidebar */}
      <Sidebar
        items={NAV_ITEMS}
        currentPath={location.pathname}
        onNavigate={(path) => navigate(path)}
      />

      {/* Main content area */}
      <div className="ml-60 flex flex-1 flex-col">
        {/* Top bar */}
        <header className="flex h-14 items-center justify-between border-b border-slate-700/50 px-6">
          <div className="flex items-center gap-4">
            <ConnectionStatus />
          </div>
          <div className="flex items-center gap-4">
            <span className="text-sm text-slate-400">{username ?? "User"}</span>
            <button
              onClick={() => {
                logout();
                navigate("/login");
              }}
              className="flex items-center gap-1.5 text-sm text-slate-400 transition-colors hover:text-red-400"
              title="Sign out"
            >
              <LogOut className="h-4 w-4" />
              Sign out
            </button>
          </div>
        </header>

        {/* Page content */}
        <main className="flex-1 overflow-auto p-6">
          <ErrorBoundary>
            <Outlet />
          </ErrorBoundary>
        </main>
      </div>
    </div>
  );
}
