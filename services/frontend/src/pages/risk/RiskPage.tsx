import { useMemo } from "react";
import { useQuery } from "@tanstack/react-query";
import { motion } from "motion/react";
import { Shield, AlertTriangle, PieChart, Activity, Power, MessageSquare, Gauge, Brain } from "lucide-react";
import { ResponsiveHeatMap } from "@nivo/heatmap";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Progress } from "@/components/ui/progress";
import { MovingBorder } from "@/components/ui/moving-border";
import { RadialGauge } from "@/components/ui/radial-gauge";
import { CardSpotlight } from "@/components/ui/card-spotlight";
import { StaggeredList } from "@/components/ui/staggered-list";
import { cn } from "@/lib/utils";
import { formatINR } from "@/lib/formatters";
import { riskApi } from "@/api/endpoints/risk";
import api from "@/api/client";

/* -------------------------------------------------------------------------- */
/*  Kill Switch Banner                                                        */
/* -------------------------------------------------------------------------- */

function KillSwitchBanner() {
  const { data: killSwitch } = useQuery<{ active: boolean }>({
    queryKey: ["kill-switch"],
    queryFn: async () => (await api.get("/risk/kill-switch")).data,
    refetchInterval: 3000,
  });

  const active = killSwitch?.active ?? false;

  const inner = (
    <Card className={cn(active ? "border-loss/50 bg-loss/5" : "border-profit/30 bg-profit/5")}>
      <CardContent className="flex items-center justify-between py-4">
        <div className="flex items-center gap-3">
          <Power className={cn("h-6 w-6", active ? "text-loss" : "text-profit")} />
          <div>
            <p className="font-semibold">
              Kill Switch:{" "}
              <span className={active ? "text-loss" : "text-profit"}>
                {active ? "ACTIVE" : "INACTIVE"}
              </span>
            </p>
            <p className="text-sm text-muted-foreground">
              {active
                ? "All trading halted. No new orders will be processed."
                : "System is operating normally."}
            </p>
          </div>
        </div>
        <p className="flex items-center gap-1.5 text-sm text-muted-foreground">
          <MessageSquare className="h-4 w-4" /> Use AI Chat to toggle kill switch
        </p>
      </CardContent>
    </Card>
  );

  if (active) {
    return (
      <MovingBorder color="var(--color-loss)" duration={2} borderWidth={2}>
        {inner}
      </MovingBorder>
    );
  }

  return inner;
}

/* -------------------------------------------------------------------------- */
/*  Value at Risk — with radial gauge                                         */
/* -------------------------------------------------------------------------- */

function VaRDashboard() {
  const { data, isLoading } = useQuery({
    queryKey: ["risk", "var"],
    queryFn: () => riskApi.getVaR(),
  });

  if (isLoading) {
    return (
      <Card>
        <CardContent className="py-8 text-center text-sm text-muted-foreground">
          Loading VaR...
        </CardContent>
      </Card>
    );
  }
  if (!data) return null;

  const portfolioValue = data.portfolio_value || 1;
  const var95Pct = Math.abs(data.var_95 / portfolioValue) * 100;

  return (
    <CardSpotlight>
      <CardHeader className="pb-3">
        <CardTitle className="flex items-center gap-2 text-sm font-medium">
          <AlertTriangle className="h-4 w-4 text-amber-400" /> Value at Risk
        </CardTitle>
      </CardHeader>
      <CardContent>
        <div className="flex items-start gap-6">
          <RadialGauge
            value={var95Pct}
            max={100}
            label="VaR 95% (% of portfolio)"
            unit="%"
            size={130}
            strokeWidth={10}
            zones={[
              { upTo: 0.33, color: "var(--color-profit)" },
              { upTo: 0.66, color: "var(--color-warn)" },
              { upTo: 1.0, color: "var(--color-loss)" },
            ]}
          />
          <div className="flex-1 grid grid-cols-2 gap-3">
            {[
              { label: "VaR 95%", value: data.var_95, color: "text-loss" },
              { label: "VaR 99%", value: data.var_99, color: "text-loss" },
              { label: "CVaR 95%", value: data.cvar_95, color: "text-amber-400" },
              { label: "Portfolio Value", value: data.portfolio_value, color: "text-primary" },
            ].map((m) => (
              <div key={m.label} className="rounded-lg bg-muted/50 p-3 text-center">
                <div className="text-xs text-muted-foreground">{m.label}</div>
                <div
                  className={cn(
                    "text-lg font-mono tabular-nums",
                    m.value === 0 ? "text-muted-foreground" : m.color,
                  )}
                >
                  {formatINR(m.value)}
                </div>
              </div>
            ))}
          </div>
        </div>
      </CardContent>
    </CardSpotlight>
  );
}

/* -------------------------------------------------------------------------- */
/*  Stress Test Scenarios — animated bars                                     */
/* -------------------------------------------------------------------------- */

function StressTestCards() {
  const { data, isLoading } = useQuery({
    queryKey: ["risk", "stress"],
    queryFn: () => riskApi.runStressTest(),
  });

  if (isLoading) {
    return (
      <Card>
        <CardContent className="py-8 text-center text-sm text-muted-foreground">
          Running stress tests...
        </CardContent>
      </Card>
    );
  }
  if (!data || data.results.length === 0) {
    return (
      <Card>
        <CardContent className="py-8 text-center text-sm text-muted-foreground">
          No stress test scenarios available.
        </CardContent>
      </Card>
    );
  }

  const maxImpact = Math.max(...data.results.map((r) => Math.abs(r.impact_pct)), 1);

  return (
    <CardSpotlight>
      <CardHeader className="pb-3">
        <CardTitle className="text-sm font-medium">Stress Test Scenarios</CardTitle>
      </CardHeader>
      <CardContent>
        <StaggeredList staggerMs={80} durationMs={300}>
          {data.results.map((r) => {
            const barWidth = Math.max((Math.abs(r.impact_pct) / maxImpact) * 100, 4);
            return (
              <div
                key={r.scenario_name}
                className="flex items-center justify-between rounded-lg bg-muted/50 px-3 py-2"
              >
                <div className="flex items-center gap-3 flex-1 min-w-0">
                  <span className="text-sm truncate">{r.scenario_name}</span>
                  <motion.div
                    className={cn(
                      "h-1.5 rounded-full",
                      r.impact < 0 ? "bg-loss/40" : "bg-profit/40",
                    )}
                    initial={{ width: 0 }}
                    animate={{ width: `${barWidth}%` }}
                    transition={{ duration: 0.4, ease: "easeOut" }}
                    style={{ maxWidth: "40%" }}
                  />
                </div>
                <div className="text-right ml-3 shrink-0">
                  <span
                    className={cn(
                      "text-sm font-mono tabular-nums",
                      r.impact < 0 ? "text-loss" : r.impact > 0 ? "text-profit" : "text-muted-foreground",
                    )}
                  >
                    {formatINR(r.impact)}
                  </span>
                  <span className="ml-2 text-xs text-muted-foreground">
                    ({r.impact_pct.toFixed(1)}%)
                  </span>
                </div>
              </div>
            );
          })}
        </StaggeredList>
      </CardContent>
    </CardSpotlight>
  );
}

/* -------------------------------------------------------------------------- */
/*  OTR — with radial gauge                                                   */
/* -------------------------------------------------------------------------- */

function OtrPanel() {
  const { data, isLoading } = useQuery({
    queryKey: ["risk", "otr"],
    queryFn: async () => (await api.get("/risk/otr")).data as {
      otr: number;
      limit: number;
      order_count: number;
      trade_count: number;
    },
    refetchInterval: 10000,
  });

  if (isLoading) {
    return (
      <Card>
        <CardContent className="py-8 text-center text-sm text-muted-foreground">
          Loading OTR...
        </CardContent>
      </Card>
    );
  }

  const otr = data?.otr ?? 0;
  const limit = data?.limit ?? 50;
  const orderCount = data?.order_count ?? 0;
  const tradeCount = data?.trade_count ?? 0;
  const pct = limit > 0 ? (otr / limit) * 100 : 0;

  const statusLabel = pct >= 100 ? "CRITICAL" : pct >= 80 ? "WARNING" : "OK";
  const statusColor =
    pct >= 100
      ? "bg-destructive text-destructive-foreground"
      : pct >= 80
        ? "bg-amber-500/20 text-amber-400 border-amber-400/50"
        : "bg-profit/20 text-profit border-profit/50";

  return (
    <CardSpotlight>
      <CardHeader className="pb-3">
        <CardTitle className="flex items-center gap-2 text-sm font-medium">
          <Gauge className="h-4 w-4 text-primary" /> OTR (Order-to-Trade Ratio)
        </CardTitle>
      </CardHeader>
      <CardContent>
        <div className="flex items-start gap-6">
          <RadialGauge
            value={otr}
            max={limit}
            label="OTR"
            size={120}
            strokeWidth={9}
            zones={[
              { upTo: 0.6, color: "var(--color-profit)" },
              { upTo: 0.8, color: "var(--color-warn)" },
              { upTo: 1.0, color: "var(--color-loss)" },
            ]}
          />
          <div className="flex-1 space-y-3">
            <div className="flex items-center justify-between">
              <span className="text-lg font-mono tabular-nums">
                {otr.toFixed(1)} / {limit.toFixed(1)}
              </span>
              <Badge variant="outline" className={cn("text-xs", statusColor)}>
                {statusLabel}
              </Badge>
            </div>
            <Progress value={Math.min(pct, 100)} className="h-2" />
            <div className="flex justify-between text-xs text-muted-foreground">
              <span>Sent: {orderCount}</span>
              <span>Filled: {tradeCount}</span>
            </div>
          </div>
        </div>
      </CardContent>
    </CardSpotlight>
  );
}

/* -------------------------------------------------------------------------- */
/*  Regime                                                                    */
/* -------------------------------------------------------------------------- */

function RegimePanel() {
  const { data, isLoading } = useQuery({
    queryKey: ["risk", "regime"],
    queryFn: async () => (await api.get("/risk/regime")).data as {
      regime: string;
      confidence: number;
      hurst?: number;
      adx?: number;
    },
    refetchInterval: 30000,
  });

  if (isLoading) {
    return (
      <Card>
        <CardContent className="py-8 text-center text-sm text-muted-foreground">
          Loading regime...
        </CardContent>
      </Card>
    );
  }

  const regime = data?.regime ?? "UNKNOWN";
  const confidence = data?.confidence ?? 0;
  const hurst = data?.hurst ?? 0.5;

  const regimeColor =
    regime === "TRENDING"
      ? "text-profit"
      : regime === "MEAN_REVERTING"
        ? "text-amber-400"
        : regime === "VOLATILE"
          ? "text-loss"
          : "text-muted-foreground";

  const volatilityLabel =
    regime === "VOLATILE" ? "high" : regime === "TRENDING" ? "low" : "normal";

  return (
    <CardSpotlight>
      <CardHeader className="pb-3">
        <CardTitle className="flex items-center gap-2 text-sm font-medium">
          <Brain className="h-4 w-4 text-primary" /> Regime
        </CardTitle>
      </CardHeader>
      <CardContent className="space-y-3">
        <div className="flex items-center justify-between">
          <span className="text-xs text-muted-foreground">Current</span>
          <span className={cn("font-semibold", regimeColor)}>{regime}</span>
        </div>
        <div className="flex items-center justify-between">
          <span className="text-xs text-muted-foreground">Confidence</span>
          <span className="font-mono tabular-nums text-sm">
            {(confidence * 100).toFixed(0)}%
          </span>
        </div>
        <div className="flex items-center justify-between">
          <span className="text-xs text-muted-foreground">Hurst</span>
          <span className="font-mono tabular-nums text-sm">{hurst.toFixed(2)}</span>
        </div>
        <div className="flex items-center justify-between">
          <span className="text-xs text-muted-foreground">Volatility</span>
          <span className="text-sm">{volatilityLabel}</span>
        </div>
      </CardContent>
    </CardSpotlight>
  );
}

/* -------------------------------------------------------------------------- */
/*  Concentration                                                             */
/* -------------------------------------------------------------------------- */

function ConcentrationPanel() {
  const { data, isLoading } = useQuery({
    queryKey: ["risk", "concentration"],
    queryFn: () => riskApi.getConcentration(),
  });

  if (isLoading) {
    return (
      <Card>
        <CardContent className="py-8 text-center text-sm text-muted-foreground">
          Checking concentration...
        </CardContent>
      </Card>
    );
  }
  if (!data) return null;

  return (
    <CardSpotlight>
      <CardHeader className="pb-3">
        <CardTitle className="flex items-center gap-2 text-sm font-medium">
          <PieChart className="h-4 w-4 text-primary" /> Concentration
        </CardTitle>
      </CardHeader>
      <CardContent>
        <div className="mb-3 flex items-center gap-2 text-sm">
          <span className="text-muted-foreground">HHI:</span>
          <span className="font-mono tabular-nums">{data.hhi.toFixed(0)}</span>
          {data.is_concentrated && (
            <Badge variant="outline" className="text-amber-400 border-amber-400/50">
              Concentrated
            </Badge>
          )}
        </div>
        {data.entries.length > 0 && (
          <StaggeredList staggerMs={50}>
            {data.entries.slice(0, 8).map((e) => (
              <div key={e.symbol} className="flex items-center justify-between text-sm">
                <span>{e.symbol}</span>
                <div className="flex items-center gap-2">
                  <Progress value={e.weight_pct} className="h-1.5 w-20" />
                  <span className="w-12 text-right font-mono text-xs tabular-nums text-muted-foreground">
                    {e.weight_pct.toFixed(1)}%
                  </span>
                </div>
              </div>
            ))}
          </StaggeredList>
        )}
      </CardContent>
    </CardSpotlight>
  );
}

/* -------------------------------------------------------------------------- */
/*  Correlations                                                              */
/* -------------------------------------------------------------------------- */

function CorrelationPanel() {
  const { data, isLoading } = useQuery({
    queryKey: ["risk", "correlations"],
    queryFn: () => riskApi.getCorrelations(),
  });

  // Transform pairs into a symmetric heatmap matrix for @nivo/heatmap
  const heatmapData = useMemo(() => {
    if (!data || data.pairs.length === 0) return [];

    // Collect unique symbols
    const symbolSet = new Set<string>();
    for (const p of data.pairs) {
      symbolSet.add(p.symbol_a);
      symbolSet.add(p.symbol_b);
    }
    const symbols = Array.from(symbolSet).sort();

    // Build correlation lookup
    const corrMap = new Map<string, number>();
    for (const p of data.pairs) {
      corrMap.set(`${p.symbol_a}:${p.symbol_b}`, p.correlation);
      corrMap.set(`${p.symbol_b}:${p.symbol_a}`, p.correlation);
    }

    // Build nivo heatmap rows: { id: symbolA, data: [{ x: symbolB, y: corr }] }
    return symbols.map((sym) => ({
      id: sym.replace("NSE:", ""),
      data: symbols.map((other) => ({
        x: other.replace("NSE:", ""),
        y: sym === other ? 1 : (corrMap.get(`${sym}:${other}`) ?? 0),
      })),
    }));
  }, [data]);

  if (isLoading) {
    return (
      <Card>
        <CardContent className="py-8 text-center text-sm text-muted-foreground">
          Computing correlations...
        </CardContent>
      </Card>
    );
  }
  if (!data) return null;

  return (
    <CardSpotlight>
      <CardHeader className="pb-3">
        <CardTitle className="flex items-center gap-2 text-sm font-medium">
          <Activity className="h-4 w-4 text-profit" /> Correlations
        </CardTitle>
      </CardHeader>
      <CardContent>
        <div className="mb-3 text-sm text-muted-foreground">
          High correlation pairs:{" "}
          <span className="font-medium text-amber-400">{data.high_correlation_count}</span>
        </div>
        {heatmapData.length > 0 ? (
          <div style={{ height: Math.max(heatmapData.length * 36 + 40, 180) }}>
            <ResponsiveHeatMap
              data={heatmapData}
              margin={{ top: 30, right: 10, bottom: 10, left: 70 }}
              axisTop={{
                tickSize: 0,
                tickPadding: 5,
                tickRotation: -45,
              }}
              axisLeft={{
                tickSize: 0,
                tickPadding: 5,
              }}
              colors={{
                type: "diverging",
                scheme: "red_yellow_green",
                minValue: -1,
                maxValue: 1,
              }}
              emptyColor="var(--color-surface-200)"
              borderWidth={1}
              borderColor="var(--color-border)"
              labelTextColor={{ from: "color", modifiers: [["darker", 2.5]] }}
              theme={{
                text: { fill: "var(--color-muted-foreground)", fontSize: 10 },
                axis: {
                  ticks: { text: { fill: "var(--color-muted-foreground)", fontSize: 10 } },
                },
                tooltip: {
                  container: {
                    background: "var(--color-card)",
                    border: "1px solid var(--color-border)",
                    borderRadius: "8px",
                    fontSize: 12,
                    color: "var(--color-foreground)",
                  },
                },
              }}
              animate
              motionConfig="gentle"
            />
          </div>
        ) : (
          <StaggeredList staggerMs={40}>
            {data.pairs.slice(0, 10).map((p, i) => (
              <div key={i} className="flex items-center justify-between text-sm">
                <span>
                  {p.symbol_a} / {p.symbol_b}
                </span>
                <span
                  className={cn(
                    "font-mono tabular-nums",
                    Math.abs(p.correlation) > 0.7
                      ? "text-amber-400"
                      : "text-muted-foreground",
                  )}
                >
                  {p.correlation.toFixed(3)}
                </span>
              </div>
            ))}
          </StaggeredList>
        )}
      </CardContent>
    </CardSpotlight>
  );
}

/* -------------------------------------------------------------------------- */
/*  Page                                                                      */
/* -------------------------------------------------------------------------- */

export default function RiskPage() {
  return (
    <div className="space-y-6">
      <motion.h1
        className="flex items-center gap-2 text-2xl font-semibold"
        initial={{ opacity: 0, y: -8 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.3 }}
      >
        <Shield className="h-6 w-6" /> Risk & Compliance
      </motion.h1>

      <KillSwitchBanner />

      <div className="grid gap-6 lg:grid-cols-2">
        <VaRDashboard />
        <StressTestCards />
        <OtrPanel />
        <RegimePanel />
        <ConcentrationPanel />
        <CorrelationPanel />
      </div>
    </div>
  );
}
