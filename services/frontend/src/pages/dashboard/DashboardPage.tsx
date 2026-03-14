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
import { SparkChart } from "@/components/ui/spark-chart";

// ---------------------------------------------------------------------------
// Static sparkline data (simulated intraday series for visual richness)
// ---------------------------------------------------------------------------

const SPARK_PORTFOLIO = [100, 102, 101, 103, 105, 104, 106, 108, 107, 110];
const SPARK_DRAWDOWN = [0, -0.5, -1.2, -0.8, -2.1, -1.5, -0.9, -1.8, -0.6, -0.3];
const SPARK_ORDERS = [2, 5, 3, 8, 6, 4, 7, 9, 5, 12];
const SPARK_CAPITAL = [40, 55, 50, 65, 60, 70, 75, 68, 80, 85];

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

function KpiCard({
  title,
  value,
  icon: Icon,
  trend,
  loading,
  sparkData,
  sparkColor,
}: {
  title: string;
  value: string;
  icon: typeof TrendingUp;
  trend?: "up" | "down" | "neutral";
  loading?: boolean;
  sparkData?: number[];
  sparkColor?: "profit" | "loss" | "muted" | "auto";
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

  // Subtle gradient overlay based on trend
  const gradientStyle: React.CSSProperties =
    trend === "up"
      ? { background: "linear-gradient(135deg, rgba(16,185,129,0.06) 0%, transparent 60%)" }
      : trend === "down"
        ? { background: "linear-gradient(135deg, rgba(239,68,68,0.06) 0%, transparent 60%)" }
        : {};

  return (
    <Card className="bg-card relative overflow-hidden">
      <CardContent className="p-4" style={gradientStyle}>
        <div className="flex items-center justify-between">
          <span className="text-[11px] text-muted-foreground uppercase tracking-wider font-medium">{title}</span>
          <Icon
            className={cn(
              "h-4 w-4",
              trend === "up" && "text-profit",
              trend === "down" && "text-loss",
              (!trend || trend === "neutral") && "text-muted-foreground",
            )}
          />
        </div>
        <div className="flex items-end justify-between mt-1.5">
          <div
            className={cn(
              "font-mono-price text-xl font-bold",
              trend === "up" && "text-profit",
              trend === "down" && "text-loss",
            )}
          >
            {value}
          </div>
          {sparkData && sparkData.length > 0 && (
            <SparkChart
              data={sparkData}
              color={sparkColor ?? "auto"}
              width={64}
              height={22}
              type="area"
            />
          )}
        </div>
      </CardContent>
    </Card>
  );
}

function StrategyStatusGrid({ strategies }: { strategies: Strategy[] }) {
  const dotColor = (s: Strategy): string => {
    if (s.enabled) {
      if (s.status === "warming") return "bg-amber-500";
      if (s.status === "halted") return "bg-destructive";
      return "bg-emerald-500";
    }
    return "bg-muted-foreground";
  };

  const badgeColor = (s: Strategy): string => {
    if (s.enabled) {
      if (s.status === "warming") return "bg-amber-500/10 text-amber-500 border-amber-500/25";
      if (s.status === "halted") return "bg-destructive/10 text-destructive border-destructive/25";
      return "bg-emerald-500/10 text-emerald-500 border-emerald-500/25";
    }
    if (s.status === "paused") return "bg-muted-foreground/10 text-muted-foreground border-muted-foreground/25";
    return "bg-muted-foreground/10 text-muted-foreground border-muted-foreground/25";
  };

  return (
    <Card>
      <CardHeader className="pb-2 pt-4 px-4">
        <div className="flex items-center justify-between">
          <CardTitle className="text-sm font-medium">Strategy Status</CardTitle>
          <span className="text-[11px] text-muted-foreground font-mono-price">
            {strategies.filter((s) => s.enabled).length} / {strategies.length}
          </span>
        </div>
      </CardHeader>
      <CardContent className="px-4 pb-4">
        <div className="flex flex-wrap gap-1.5">
          {strategies.length === 0 && (
            <p className="text-sm text-muted-foreground">No strategies loaded</p>
          )}
          {strategies.map((s) => (
            <Badge
              key={s.id}
              variant="outline"
              className={cn(
                "gap-1.5 text-[11px] py-1 px-2.5 font-medium",
                badgeColor(s),
              )}
            >
              <div
                className={cn(
                  "h-1.5 w-1.5 rounded-full shrink-0",
                  dotColor(s),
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
      <CardHeader className="pb-2 pt-4 px-4">
        <CardTitle className="text-sm font-medium">Recent Fills</CardTitle>
      </CardHeader>
      <CardContent className="px-4 pb-4">
        {fills.length === 0 ? (
          <p className="text-sm text-muted-foreground">No fills today</p>
        ) : (
          <div className="space-y-2">
            {fills.map((o) => (
              <div
                key={o.id}
                className="flex items-center justify-between text-xs border-b border-border/30 pb-1.5 last:border-0 last:pb-0"
              >
                <div className="flex items-center gap-2">
                  <Badge
                    variant="outline"
                    className={cn(
                      "text-[10px] px-1.5 py-0 font-bold",
                      o.side === "buy" ? "text-profit border-profit/30" : "text-loss border-loss/30",
                    )}
                  >
                    {o.side.toUpperCase()}
                  </Badge>
                  <span className="font-medium">{o.symbol}</span>
                  <span className="text-muted-foreground font-mono-price">x{o.quantity}</span>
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
    UNKNOWN: "text-muted-foreground",
  };

  const regimeGlow: Record<string, string> = {
    TRENDING: "border-l-emerald-500/50",
    MEAN_REVERTING: "border-l-blue-500/50",
    VOLATILE: "border-l-amber-500/50",
    RANDOM_WALK: "border-l-muted-foreground/30",
    UNKNOWN: "border-l-muted-foreground/30",
  };

  const regimeName = regime?.regime ?? "UNKNOWN";

  return (
    <Card className={cn("border-l-4", regimeGlow[regimeName] ?? "border-l-muted-foreground/30")}>
      <CardHeader className="pb-2 pt-4 px-4">
        <CardTitle className="text-sm font-medium">Market Regime</CardTitle>
      </CardHeader>
      <CardContent className="px-4 pb-4">
        {!regime ? (
          <Skeleton className="h-6 w-32" />
        ) : (
          <div className="space-y-1">
            <span className={cn("text-lg font-bold tracking-tight", regimeColor[regimeName] ?? "text-foreground")}>
              {regimeName}
            </span>
            <div className="text-xs text-muted-foreground font-mono-price">
              Confidence: {(regime.confidence * 100).toFixed(0)}%
              {regime.hurst != null && ` \u00b7 Hurst: ${regime.hurst.toFixed(2)}`}
            </div>
          </div>
        )}
      </CardContent>
    </Card>
  );
}

function ServiceStatusFooter({ killSwitchActive }: { killSwitchActive: boolean }) {
  return (
    <div
      className="flex items-center gap-5 text-xs text-muted-foreground border-t border-border/40 pt-3"
      data-testid="service-status"
    >
      {["scout", "forge", "brain", "rider"].map((svc) => (
        <div key={svc} className="flex items-center gap-1.5">
          <div className="h-1.5 w-1.5 rounded-full bg-emerald-500" />
          <span className="font-medium">{svc}</span>
        </div>
      ))}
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
  const enabledStrategies = strategies.filter((s) => s.enabled).length;
  const capitalDeployed = livePnl?.capital_deployed ?? 0;
  const todaysOrders = summary?.todays_orders ?? orders.length;

  return (
    <div className="space-y-3">
      {/* -- Top Banner: Title + GO/NO-GO + P&L + IST Clock -- */}
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-4">
          <h1 className="text-2xl font-bold tracking-tight">Command Center</h1>
          <SystemStatusDot active={killSwitchActive} />
        </div>
        <div className="flex items-center gap-6">
          <div className="text-right">
            <div className="text-[11px] text-muted-foreground uppercase tracking-wider font-medium">Day P&L</div>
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
          <div className="border-l border-border/50 pl-4">
            <ISTClock />
          </div>
        </div>
      </div>

      {/* -- E1: Floating P&L Ticker -- */}
      {tickerItems.length > 0 && <PnlTicker items={tickerItems} />}

      {/* -- KPI Row: 5 Cards with sparklines -- */}
      <div className="grid grid-cols-2 gap-2.5 md:grid-cols-3 lg:grid-cols-5">
        <KpiCard
          title="Portfolio Value"
          value={formatINR(portfolioValue)}
          icon={Wallet}
          loading={summaryLoading}
          sparkData={SPARK_PORTFOLIO}
          sparkColor="auto"
        />
        <KpiCard
          title="Max Drawdown"
          value={`${maxDrawdown.toFixed(1)}%`}
          icon={TrendingDown}
          trend={maxDrawdown > 5 ? "down" : "neutral"}
          loading={summaryLoading}
          sparkData={SPARK_DRAWDOWN}
          sparkColor="loss"
        />
        <KpiCard
          title="Active Strategies"
          value={`${enabledStrategies} / ${strategies.length}`}
          icon={Activity}
          loading={summaryLoading}
        />
        <KpiCard
          title="Today's Orders"
          value={String(todaysOrders)}
          icon={BarChart3}
          loading={summaryLoading}
          sparkData={SPARK_ORDERS}
          sparkColor="muted"
        />
        <KpiCard
          title="Capital Deployed"
          value={formatINR(capitalDeployed)}
          icon={TrendingUp}
          loading={summaryLoading}
          sparkData={SPARK_CAPITAL}
          sparkColor="auto"
        />
      </div>

      {/* -- Strategy Status (full-width badge grid) -- */}
      <StrategyStatusGrid strategies={strategies} />

      {/* -- Main Grid: Regime + Fills side by side -- */}
      <div className="grid gap-2.5 lg:grid-cols-2">
        <RegimeCard regime={regime} loading={regimeLoading} />
        <RecentFills orders={orders} />
      </div>

      {/* -- Service Status Footer -- */}
      <ServiceStatusFooter killSwitchActive={killSwitchActive} />
    </div>
  );
}
