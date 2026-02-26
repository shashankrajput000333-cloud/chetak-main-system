import { useState, useEffect, useCallback } from "react";
import { Outlet, useLocation } from "react-router-dom";
import { AnimatePresence, motion } from "motion/react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { Sidebar } from "@/components/layout/sidebar";
import { Header } from "@/components/layout/header";
import { CommandPalette } from "@/components/layout/command-palette";
import { KillSwitchBanner } from "@/components/trading/kill-switch-banner";
import ErrorBoundary from "@/components/feedback/ErrorBoundary";
import { Toaster } from "@/components/ui/sonner";
import { useUIStore } from "@/stores/uiStore";
import api from "@/api/client";
import { toast } from "sonner";

const KILL_SWITCH_POLL_MS = 3000;

interface KillSwitchResponse {
  active: boolean;
  reason?: string;
  activated_at?: string;
}

export default function AppShell() {
  const [cmdOpen, setCmdOpen] = useState(false);
  const queryClient = useQueryClient();
  const location = useLocation();
  const density = useUIStore((s) => s.density);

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

  // Poll kill switch status
  const { data: killSwitch } = useQuery<KillSwitchResponse>({
    queryKey: ["kill-switch"],
    queryFn: async () => {
      const res = await api.get("/risk/kill-switch");
      return res.data;
    },
    refetchInterval: KILL_SWITCH_POLL_MS,
    retry: 1,
    staleTime: 2000,
  });

  const killSwitchActive = killSwitch?.active ?? false;

  // Toggle kill switch mutation
  const toggleMutation = useMutation({
    mutationFn: async () => {
      if (killSwitchActive) {
        await api.post("/risk/kill-switch/deactivate");
      } else {
        await api.post("/risk/kill-switch/activate", {
          reason: "Manual activation from UI",
        });
      }
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["kill-switch"] });
      toast.success(
        killSwitchActive
          ? "Kill switch deactivated"
          : "Kill switch activated — all trading halted",
      );
    },
    onError: () => {
      toast.error("Failed to toggle kill switch");
    },
  });

  const handleKillSwitchToggle = useCallback(() => {
    toggleMutation.mutate();
  }, [toggleMutation]);

  return (
    <div className="flex min-h-screen bg-background" data-density={density}>
      <Sidebar />

      {/* Main content — margin matches sidebar width via CSS var or fixed value */}
      <div className="flex flex-1 flex-col ml-[60px] peer-data-[collapsed=false]:ml-[240px] transition-all duration-200"
        style={{ marginLeft: "var(--sidebar-width, 60px)" }}
      >
        <KillSwitchBanner isActive={killSwitchActive} />

        <Header
          onSearchClick={() => setCmdOpen(true)}
          killSwitchActive={killSwitchActive}
          killSwitchLoading={toggleMutation.isPending}
          onKillSwitchToggle={handleKillSwitchToggle}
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
      <CommandPalette
        open={cmdOpen}
        onOpenChange={setCmdOpen}
        onKillSwitchToggle={handleKillSwitchToggle}
      />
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
