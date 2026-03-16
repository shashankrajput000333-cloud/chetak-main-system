import { useState, useEffect, Suspense, useMemo } from "react";
import { useQuery } from "@tanstack/react-query";
import { ResponsiveGridLayout, useContainerWidth } from "react-grid-layout";
import { motion } from "motion/react";
import { Card } from "@/components/ui/card";
import { AuroraBackground } from "@/components/ui/aurora-background";
import { TextGenerateEffect } from "@/components/ui/text-generate-effect";
import { NumberTicker } from "@/components/ui/number-ticker";
import { Clock } from "lucide-react";
import { cn } from "@/lib/utils";
import { formatINR, formatISTTime } from "@/lib/formatters";
import { dashboardApi, type DashboardSummary, type LivePnl } from "@/api/endpoints/dashboard";
import { tradingApi } from "@/lib/api";
import api from "@/api/client";
import type { Position } from "@/lib/types";
import { PnlTicker } from "@/components/trading/pnl-ticker";
import { useLayoutPersist } from "@/hooks/useLayoutPersist";
import { widgetRegistry } from "./widget-registry";
import { WorkspaceSelector } from "./components/workspace-selector";
import { WidgetSkeleton } from "./components/WidgetSkeleton";
import { useConnectionStore } from "@/stores/connectionStore";

const HEALTH_POLL_MS = 15_000;

// ---------------------------------------------------------------------------
// Sub-components (kept from v3 — header elements)
// ---------------------------------------------------------------------------

function SystemStatusDot({ active }: { active: boolean }) {
  return (
    <div className="flex items-center gap-2" data-testid="system-status-dot">
      <div
        className={cn(
          "h-3 w-3 rounded-full",
          active ? "bg-destructive animate-pulse" : "bg-emerald-500 status-dot-pulse",
        )}
      />
      <span className={cn("text-sm font-bold tracking-wide", active ? "text-destructive" : "text-emerald-500")}>
        {active ? "HALTED" : "GO"}
      </span>
    </div>
  );
}

function ISTClock() {
  const [now, setNow] = useState(new Date());

  useEffect(() => {
    const t = setInterval(() => setNow(new Date()), 1000);
    return () => clearInterval(t);
  }, []);

  return (
    <div className="flex items-center gap-1.5 text-muted-foreground" data-testid="ist-clock">
      <Clock className="h-3.5 w-3.5" />
      <span className="font-mono-price text-sm">{formatISTTime(now)}</span>
      <span className="text-xs">IST</span>
    </div>
  );
}

// ---------------------------------------------------------------------------
// Service Status Footer — real health checks
// ---------------------------------------------------------------------------

type ServiceHealth = "healthy" | "degraded" | "down";

function ServiceStatusFooter({ killSwitchActive }: { killSwitchActive: boolean }) {
  const wsStatus = useConnectionStore((s) => s.status);

  const { data: backendHealth } = useQuery<Record<string, string>>({
    queryKey: ["system-health"],
    queryFn: async () => {
      const res = await api.get("/system/health");
      return res.data ?? {};
    },
    refetchInterval: HEALTH_POLL_MS,
    retry: 1,
    staleTime: 10_000,
  });

  const getServiceStatus = (name: string): ServiceHealth => {
    if (name === "scout") {
      // Scout health inferred from WebSocket (which relays ticks from scout)
      return wsStatus === "connected" ? "healthy" : wsStatus === "reconnecting" ? "degraded" : "down";
    }
    if (!backendHealth) return "degraded";
    // Backend health endpoint returns service statuses
    const val = backendHealth[name] ?? backendHealth.status;
    if (val === "healthy" || val === "ok") return "healthy";
    if (val) return "degraded";
    return "down";
  };

  const dotColor = (status: ServiceHealth) => {
    if (status === "healthy") return "bg-emerald-500 status-dot-pulse";
    if (status === "degraded") return "bg-amber-500 animate-pulse";
    return "bg-destructive";
  };

  return (
    <div
      className="flex items-center gap-5 text-xs text-muted-foreground border-t border-border/40 pt-3"
      data-testid="service-status"
    >
      {["scout", "forge", "brain", "rider"].map((svc) => {
        const status = getServiceStatus(svc);
        return (
          <div key={svc} className="flex items-center gap-1.5">
            <div className={cn("h-1.5 w-1.5 rounded-full", dotColor(status))} />
            <span className="font-medium">{svc}</span>
          </div>
        );
      })}
      <div className="ml-auto flex items-center gap-2">
        <span className="text-muted-foreground">Kill Switch:</span>
        <span
          className={cn(
            "font-bold",
            killSwitchActive ? "text-destructive" : "text-emerald-500",
          )}
        >
          {killSwitchActive ? "ACTIVE" : "OFF"}
        </span>
      </div>
    </div>
  );
}

// ---------------------------------------------------------------------------
// Main Component
// ---------------------------------------------------------------------------

export default function DashboardPage() {
  const { layouts, onLayoutChange, loadWorkspace, saveWorkspace } = useLayoutPersist();

  const { data: summary } = useQuery<DashboardSummary>({
    queryKey: ["dashboard-summary"],
    queryFn: () => dashboardApi.getSummary(),
    staleTime: 10_000,
    refetchInterval: 15_000,
  });

  const { data: livePnl } = useQuery<LivePnl>({
    queryKey: ["live-pnl"],
    queryFn: () => dashboardApi.getLivePnl(),
    refetchInterval: 3000,
    staleTime: 2000,
  });

  const { data: killSwitch } = useQuery<{ active: boolean }>({
    queryKey: ["kill-switch"],
    queryFn: async () => {
      const res = await api.get("/risk/kill-switch/status");
      return { active: res.data?.is_active ?? false };
    },
    refetchInterval: 3000,
    staleTime: 2000,
  });

  const { data: positionsRes } = useQuery({
    queryKey: ["positions"],
    queryFn: () => tradingApi.listPositions(),
    refetchInterval: 5000,
  });

  const killSwitchActive = killSwitch?.active ?? false;
  const positions: Position[] = positionsRes?.data ?? [];
  const tickerItems = positions.map((p) => ({ symbol: p.symbol, pnl: p.pnl ?? 0 }));
  const dayPnl = livePnl?.day_pnl ?? summary?.day_pnl ?? 0;

  // Container width for responsive grid (v2 hook auto-creates ref)
  const { width: containerWidth, containerRef: gridContainerRef } = useContainerWidth();

  // Determine which widget IDs are in the current layout
  const activeWidgetIds = useMemo(() => {
    const lgLayout = layouts.lg ?? [];
    return lgLayout.map((item) => item.i);
  }, [layouts]);

  return (
    <div className="space-y-3">
      {/* -- Aurora Header: Title + GO/NO-GO + Workspace + P&L + IST Clock -- */}
      <AuroraBackground className="rounded-xl px-5 py-4">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-4">
            <TextGenerateEffect
              words="Command Center"
              className="text-2xl font-bold tracking-tight"
              delay={60}
            />
            <SystemStatusDot active={killSwitchActive} />
          </div>
          <div className="flex items-center gap-6">
            <WorkspaceSelector
              onWorkspaceChange={loadWorkspace}
              onSaveCurrent={saveWorkspace}
            />
            <div className="text-right">
              <div className="text-[11px] text-muted-foreground uppercase tracking-wider font-medium">Day P&L</div>
              <div
                className={cn(
                  "font-mono-price text-xl font-bold",
                  dayPnl >= 0 ? "text-profit" : "text-loss",
                )}
              >
                {dayPnl >= 0 ? "+" : ""}
                <NumberTicker
                  value={dayPnl}
                  formatter={(v) => formatINR(Math.abs(v))}
                  stiffness={80}
                  damping={25}
                />
              </div>
            </div>
            <div className="border-l border-border/50 pl-4">
              <ISTClock />
            </div>
          </div>
        </div>
      </AuroraBackground>

      {/* -- Floating P&L Ticker -- */}
      {tickerItems.length > 0 && <PnlTicker items={tickerItems} />}

      {/* -- Widget Grid (react-grid-layout v2) -- */}
      <div ref={gridContainerRef}>
        {containerWidth > 0 && (
          <ResponsiveGridLayout
            width={containerWidth}
            layouts={layouts}
            breakpoints={{ lg: 1200, md: 768, sm: 480 }}
            cols={{ lg: 24, md: 16, sm: 8 }}
            rowHeight={40}
            dragConfig={{ enabled: false, bounded: false, threshold: 3 }}
            resizeConfig={{ enabled: false, handles: ["se"] }}
            onLayoutChange={onLayoutChange}
            margin={[8, 8] as const}
            containerPadding={[0, 0] as const}
          >
            {activeWidgetIds.map((widgetId) => {
              const def = widgetRegistry.get(widgetId);
              if (!def) return null;
              const Widget = def.component;
              return (
                <div key={widgetId}>
                  <motion.div
                    className="h-full"
                    initial={{ opacity: 0, y: 8 }}
                    animate={{ opacity: 1, y: 0 }}
                    transition={{ duration: 0.2, delay: 0.05 }}
                  >
                    <Card className="h-full overflow-hidden p-3">
                      <Suspense fallback={<WidgetSkeleton />}>
                        <Widget />
                      </Suspense>
                    </Card>
                  </motion.div>
                </div>
              );
            })}
          </ResponsiveGridLayout>
        )}
      </div>

      {/* -- Service Status Footer -- */}
      <ServiceStatusFooter killSwitchActive={killSwitchActive} />
    </div>
  );
}
