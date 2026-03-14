import { useState, useEffect } from "react";
import { useQuery } from "@tanstack/react-query";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Skeleton } from "@/components/ui/skeleton";
import {
  TrendingUp,
  TrendingDown,
  Activity,
  BarChart3,
  Wallet,
  Clock,
} from "lucide-react";
import { cn } from "@/lib/utils";
import { formatINR, formatISTTime } from "@/lib/formatters";
import { dashboardApi, type DashboardSummary, type LivePnl } from "@/api/endpoints/dashboard";
import { riskApi, type RegimeInfo } from "@/api/endpoints/risk";
import { tradingApi, strategiesApi } from "@/lib/api";
import api from "@/api/client";
import type { Order, Position, Strategy } from "@/lib/types";
import { PnlTicker } from "@/components/trading/pnl-ticker";

// ---------------------------------------------------------------------------
// Sub-components
// ---------------------------------------------------------------------------

function SystemStatusDot({ active }: { active: boolean }) {
  return (
    <div className="flex items-center gap-2" data-testid="system-status-dot">
      <div
        className={cn(
          "h-3 w-3 rounded-full",
          active ? "bg-destructive animate-pulse" : "bg-emerald-500",
        )}
      />
      <span className={cn("text-sm font-medium", active ? "text-destructive" : "text-emerald-500")}>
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

function KpiCard({
  title,
  value,
  icon: Icon,
  trend,
  loading,
}: {
  title: string;
  value: string;
  icon: typeof TrendingUp;
  trend?: "up" | "down" | "neutral";
  loading?: boolean;
}) {
  if (loading) {
    return (
      <Card className="bg-card">
        <CardContent className="p-4">
          <Skeleton className="h-4 w-20 mb-2" />
          <Skeleton className="h-6 w-28" />
        </CardContent>
      </Card>
    );
  }

  return (
    <Card className="bg-card">
      <CardContent className="p-4">
        <div className="flex items-center justify-between">
          <span className="text-xs text-muted-foreground uppercase tracking-wide">{title}</span>
          <Icon
            className={cn(
              "h-4 w-4",
              trend === "up" && "text-profit",
              trend === "down" && "text-loss",
              (!trend || trend === "neutral") && "text-muted-foreground",
            )}
          />
        </div>
        <div
          className={cn(
            "mt-1 font-mono-price text-lg font-semibold",
            trend === "up" && "text-profit",
            trend === "down" && "text-loss",
          )}
        >
          {value}
        </div>
      </CardContent>
    </Card>
  );
}

function StrategyStatusGrid({ strategies }: { strategies: Strategy[] }) {
  const statusColor: Record<string, string> = {
    active: "bg-emerald-500/15 text-emerald-500 border-emerald-500/30",
    warming: "bg-amber-500/15 text-amber-500 border-amber-500/30",
    paused: "bg-muted-foreground/15 text-muted-foreground border-muted-foreground/30",
    halted: "bg-destructive/15 text-destructive border-destructive/30",
    stopped: "bg-muted-foreground/15 text-muted-foreground border-muted-foreground/30",
  };

  return (
    <Card>
      <CardHeader className="pb-3">
        <CardTitle className="text-sm font-medium">Strategy Status</CardTitle>
      </CardHeader>
      <CardContent>
        <div className="flex flex-wrap gap-2">
          {strategies.length === 0 && (
            <p className="text-sm text-muted-foreground">No strategies loaded</p>
          )}
          {strategies.map((s) => (
            <Badge
              key={s.id}
              variant="outline"
              className={cn(
                "gap-1 text-xs",
                statusColor[s.status ?? "stopped"] ?? statusColor.stopped,
              )}
            >
              <div
                className={cn(
                  "h-1.5 w-1.5 rounded-full",
                  s.status === "active" && "bg-emerald-500",
                  s.status === "warming" && "bg-amber-500",
                  s.status === "paused" && "bg-muted-foreground",
                  s.status === "halted" && "bg-destructive",
                  s.status === "stopped" && "bg-muted-foreground",
                )}
              />
              {s.name}
            </Badge>
          ))}
        </div>
      </CardContent>
    </Card>
  );
}

function RecentFills({ orders }: { orders: Order[] }) {
  const fills = orders
    .filter((o) => o.status === "filled")
    .slice(0, 8);

  return (
    <Card>
      <CardHeader className="pb-3">
        <CardTitle className="text-sm font-medium">Recent Fills</CardTitle>
      </CardHeader>
      <CardContent>
        {fills.length === 0 ? (
          <p className="text-sm text-muted-foreground">No fills today</p>
        ) : (
          <div className="space-y-1.5">
            {fills.map((o) => (
              <div key={o.id} className="flex items-center justify-between text-xs">
                <div className="flex items-center gap-2">
                  <Badge
                    variant="outline"
                    className={cn(
                      "text-[10px]",
                      o.side === "buy" ? "text-profit border-profit/30" : "text-loss border-loss/30",
                    )}
                  >
                    {o.side.toUpperCase()}
                  </Badge>
                  <span className="font-medium">{o.symbol}</span>
                  <span className="text-muted-foreground">×{o.quantity}</span>
                </div>
                <span className="font-mono-price text-muted-foreground">
                  {formatINR((o.price_paisa ?? o.price ?? 0) / 100)}
                </span>
              </div>
            ))}
          </div>
        )}
      </CardContent>
    </Card>
  );
}

function RegimeCard({ regime }: { regime: RegimeInfo | undefined; loading: boolean }) {
  const regimeColor: Record<string, string> = {
    TRENDING: "text-profit",
    MEAN_REVERTING: "text-info",
    VOLATILE: "text-warn",
    RANDOM_WALK: "text-muted-foreground",
  };

  return (
    <Card>
      <CardHeader className="pb-3">
        <CardTitle className="text-sm font-medium">Market Regime</CardTitle>
      </CardHeader>
      <CardContent>
        {!regime ? (
          <Skeleton className="h-6 w-32" />
        ) : (
          <div className="space-y-1">
            <span className={cn("text-lg font-semibold", regimeColor[regime.regime] ?? "text-foreground")}>
              {regime.regime}
            </span>
            <div className="text-xs text-muted-foreground">
              Confidence: {(regime.confidence * 100).toFixed(0)}%
              {regime.hurst != null && ` · Hurst: ${regime.hurst.toFixed(2)}`}
            </div>
          </div>
        )}
      </CardContent>
    </Card>
  );
}

function ServiceStatusFooter({ killSwitchActive }: { killSwitchActive: boolean }) {
  return (
    <div className="flex items-center gap-4 text-xs text-muted-foreground" data-testid="service-status">
      {["scout", "forge", "brain", "rider"].map((svc) => (
        <div key={svc} className="flex items-center gap-1">
          <div className="h-1.5 w-1.5 rounded-full bg-emerald-500" />
          <span>{svc}</span>
        </div>
      ))}
      <span className="ml-auto">
        Kill Switch: {killSwitchActive ? "ACTIVE" : "OFF"}
      </span>
    </div>
  );
}

// ---------------------------------------------------------------------------
// Main Component
// ---------------------------------------------------------------------------

export default function DashboardPage() {
  // Data queries
  const { data: summary, isLoading: summaryLoading } = useQuery<DashboardSummary>({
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

  const { data: strategiesRes } = useQuery({
    queryKey: ["strategies"],
    queryFn: () => strategiesApi.list(),
    staleTime: 15_000,
    refetchInterval: 15_000,
  });

  const { data: ordersRes } = useQuery({
    queryKey: ["orders"],
    queryFn: () => tradingApi.listOrders(),
    refetchInterval: 5000,
  });

  const { data: positionsRes } = useQuery({
    queryKey: ["positions"],
    queryFn: () => tradingApi.listPositions(),
    refetchInterval: 5000,
  });

  const { data: regime, isLoading: regimeLoading } = useQuery<RegimeInfo>({
    queryKey: ["regime"],
    queryFn: () => riskApi.getRegime(),
    staleTime: 10_000,
    refetchInterval: 10_000,
  });

  const killSwitchActive = killSwitch?.active ?? false;
  const strategies: Strategy[] = strategiesRes?.data ?? [];
  const orders: Order[] = ordersRes?.data ?? [];
  const positions: Position[] = positionsRes?.data ?? [];
  const tickerItems = positions.map((p) => ({ symbol: p.symbol, pnl: p.pnl ?? 0 }));

  const dayPnl = livePnl?.day_pnl ?? summary?.day_pnl ?? 0;
  const portfolioValue = summary?.portfolio_value ?? 0;
  const maxDrawdown = summary?.max_drawdown_pct ?? 0;
  const activeStrategies = strategies.filter((s) => s.status === "active").length;
  const capitalDeployed = livePnl?.capital_deployed ?? 0;
  const todaysOrders = summary?.todays_orders ?? orders.length;

  return (
    <div className="space-y-4">
      {/* ── Top Banner: GO/NO-GO + P&L + IST Clock ── */}
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-4">
          <h1 className="text-2xl font-semibold">Command Center</h1>
          <SystemStatusDot active={killSwitchActive} />
        </div>
        <div className="flex items-center gap-6">
          <div className="text-right">
            <div className="text-xs text-muted-foreground uppercase">Day P&L</div>
            <div
              className={cn(
                "font-mono-price text-xl font-bold",
                dayPnl >= 0 ? "text-profit" : "text-loss",
              )}
            >
              {dayPnl >= 0 ? "+" : ""}
              {formatINR(dayPnl)}
            </div>
          </div>
          <ISTClock />
        </div>
      </div>

      {/* ── E1: Floating P&L Ticker ── */}
      {tickerItems.length > 0 && <PnlTicker items={tickerItems} />}

      {/* ── KPI Row: 5 Cards ── */}
      <div className="grid grid-cols-2 gap-3 md:grid-cols-3 lg:grid-cols-5">
        <KpiCard
          title="Portfolio Value"
          value={formatINR(portfolioValue)}
          icon={Wallet}
          loading={summaryLoading}
        />
        <KpiCard
          title="Max Drawdown"
          value={`${maxDrawdown.toFixed(1)}%`}
          icon={TrendingDown}
          trend={maxDrawdown > 5 ? "down" : "neutral"}
          loading={summaryLoading}
        />
        <KpiCard
          title="Active Strategies"
          value={`${activeStrategies} / ${strategies.length}`}
          icon={Activity}
          loading={summaryLoading}
        />
        <KpiCard
          title="Today's Orders"
          value={String(todaysOrders)}
          icon={BarChart3}
          loading={summaryLoading}
        />
        <KpiCard
          title="Capital Deployed"
          value={formatINR(capitalDeployed)}
          icon={TrendingUp}
          loading={summaryLoading}
        />
      </div>

      {/* ── Main Grid: Strategy Status + Fills + Regime ── */}
      <div className="grid gap-3 lg:grid-cols-3">
        <div className="lg:col-span-2">
          <StrategyStatusGrid strategies={strategies} />
        </div>
        <div className="space-y-3">
          <RegimeCard regime={regime} loading={regimeLoading} />
          <RecentFills orders={orders} />
        </div>
      </div>

      {/* ── Service Status Footer ── */}
      <ServiceStatusFooter killSwitchActive={killSwitchActive} />
    </div>
  );
}
