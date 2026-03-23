import { useState, useEffect } from "react";
import { Outlet, useLocation } from "react-router-dom";
import { AnimatePresence, motion } from "motion/react";
import { useQuery } from "@tanstack/react-query";
import { Sidebar } from "@/components/layout/sidebar";
import { Header } from "@/components/layout/header";
import { CommandPalette } from "@/components/layout/command-palette";
import { KillSwitchBanner } from "@/components/trading/kill-switch-banner";
import ErrorBoundary from "@/components/feedback/ErrorBoundary";
import { Toaster } from "@/components/ui/sonner";
import { useUIStore } from "@/stores/uiStore";
import { useWebSocket } from "@/hooks/useWebSocket";
import { wsClient } from "@/api/websocket";
import api from "@/api/client";

const KILL_SWITCH_POLL_MS = 3000;

interface KillSwitchResponse {
  active: boolean;
  reason?: string;
  activated_at?: string;
}

export default function AppShell() {
  const [cmdOpen, setCmdOpen] = useState(false);
  const location = useLocation();
  const density = useUIStore((s) => s.density);
  const colorBlind = useUIStore((s) => s.colorBlind);
  const reducedMotion = useUIStore((s) => s.reducedMotion);

  // Global WebSocket connection — initializes on auth, subscribes to core channels
  const { isConnected } = useWebSocket();

  useEffect(() => {
    if (isConnected) {
      wsClient.subscribe("orders");
      wsClient.subscribe("positions");
      wsClient.subscribe("strategy_status");
    }
  }, [isConnected]);

  // Ctrl+K keyboard shortcut
  useEffect(() => {
    const handler = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key === "k") {
        e.preventDefault();
        setCmdOpen((o) => !o);
      }
    };
    document.addEventListener("keydown", handler);
    return () => document.removeEventListener("keydown", handler);
  }, []);

  // Poll kill switch status (display only — toggle via AI Chat T3)
  const { data: killSwitch } = useQuery<KillSwitchResponse>({
    queryKey: ["kill-switch"],
    queryFn: async () => {
      const res = await api.get("/risk/kill-switch/status");
      return { active: res.data?.is_active ?? false, reason: res.data?.reason };
    },
    refetchInterval: KILL_SWITCH_POLL_MS,
    retry: 1,
    staleTime: 2000,
  });

  const killSwitchActive = killSwitch?.active ?? false;

  return (
    <div
      className="flex min-h-screen bg-background"
      data-density={density}
      data-colorblind={colorBlind ? "true" : undefined}
      data-reduced-motion={reducedMotion ? "true" : undefined}
    >
      <Sidebar />

      <div
        className="flex flex-1 flex-col transition-all duration-200"
        style={{ marginLeft: "var(--sidebar-width, 60px)" }}
      >
        <KillSwitchBanner isActive={killSwitchActive} />

        <Header
          onSearchClick={() => setCmdOpen(true)}
          killSwitchActive={killSwitchActive}
        />

        <main className="flex-1 overflow-auto p-6">
          <ErrorBoundary>
            <AnimatePresence mode="wait">
              <motion.div
                key={location.pathname}
                initial={{ opacity: 0, y: 8 }}
                animate={{ opacity: 1, y: 0 }}
                exit={{ opacity: 0, y: -8 }}
                transition={{ duration: 0.15, ease: "easeOut" }}
              >
                <Outlet />
              </motion.div>
            </AnimatePresence>
          </ErrorBoundary>
        </main>
      </div>

      {/* Global overlays */}
      <CommandPalette open={cmdOpen} onOpenChange={setCmdOpen} />
      <Toaster
        position="bottom-right"
        toastOptions={{
          style: {
            background: "var(--color-card)",
            border: "1px solid var(--color-border)",
            color: "var(--color-foreground)",
          },
        }}
      />
    </div>
  );
}
