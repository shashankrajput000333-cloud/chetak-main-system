import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { Shield, AlertTriangle, PieChart, Activity, Power } from "lucide-react";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Progress } from "@/components/ui/progress";
import { Separator } from "@/components/ui/separator";
import { cn } from "@/lib/utils";
import { formatINR } from "@/lib/formatters";
import { riskApi } from "@/api/endpoints/risk";
import api from "@/api/client";
import PinChallenge from "@/components/forms/PinChallenge";
import { useState, useCallback } from "react";

function KillSwitchBanner() {
  const queryClient = useQueryClient();
  const [pinOpen, setPinOpen] = useState(false);

  const { data: killSwitch } = useQuery<{ active: boolean }>({
    queryKey: ["kill-switch"],
    queryFn: async () => (await api.get("/risk/kill-switch")).data,
    refetchInterval: 3000,
  });

  const toggleMutation = useMutation({
    mutationFn: (pin: string) =>
      api.post("/risk/kill-switch/toggle", null, {
        headers: { "X-Trading-PIN": pin },
      }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["kill-switch"] }),
  });

  const active = killSwitch?.active ?? false;

  const handlePin = useCallback(
    (pin: string) => {
      setPinOpen(false);
      toggleMutation.mutate(pin);
    },
    [toggleMutation],
  );

  return (
    <>
      <Card className={cn(active && "border-loss/50 bg-loss/5")}>
        <CardContent className="flex items-center justify-between py-4">
          <div className="flex items-center gap-3">
            <Power className={cn("h-6 w-6", active ? "text-loss" : "text-muted-foreground")} />
            <div>
              <p className="font-semibold">
                Kill Switch: <span className={active ? "text-loss" : "text-profit"}>{active ? "ACTIVE" : "INACTIVE"}</span>
              </p>
              <p className="text-sm text-muted-foreground">
                {active ? "All trading halted. No new orders will be processed." : "System is operating normally."}
              </p>
            </div>
          </div>
          <Button
            variant={active ? "outline" : "destructive"}
            onClick={() => setPinOpen(true)}
            disabled={toggleMutation.isPending}
          >
            {active ? "Deactivate" : "Activate Kill Switch"}
          </Button>
        </CardContent>
      </Card>
      <PinChallenge
        open={pinOpen}
        onClose={() => setPinOpen(false)}
        onSubmit={handlePin}
        title={active ? "Deactivate Kill Switch" : "Activate Kill Switch"}
        length={4}
      />
    </>
  );
}

function VaRDashboard() {
  const { data, isLoading } = useQuery({
    queryKey: ["risk", "var"],
    queryFn: () => riskApi.getVaR(),
  });

  if (isLoading) return <Card><CardContent className="py-8 text-center text-sm text-muted-foreground">Loading VaR...</CardContent></Card>;
  if (!data) return null;

  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-2 text-sm font-medium">
          <AlertTriangle className="h-4 w-4 text-amber-400" /> Value at Risk
        </CardTitle>
      </CardHeader>
      <CardContent>
        <div className="grid grid-cols-2 gap-3">
          <div className="rounded-lg bg-muted/50 p-3 text-center">
            <div className="text-xs text-muted-foreground">VaR 95%</div>
            <div className="text-lg font-mono tabular-nums text-loss">{formatINR(data.var_95)}</div>
          </div>
          <div className="rounded-lg bg-muted/50 p-3 text-center">
            <div className="text-xs text-muted-foreground">VaR 99%</div>
            <div className="text-lg font-mono tabular-nums text-loss">{formatINR(data.var_99)}</div>
          </div>
          <div className="rounded-lg bg-muted/50 p-3 text-center">
            <div className="text-xs text-muted-foreground">CVaR 95%</div>
            <div className="text-lg font-mono tabular-nums text-amber-400">{formatINR(data.cvar_95)}</div>
          </div>
          <div className="rounded-lg bg-muted/50 p-3 text-center">
            <div className="text-xs text-muted-foreground">Portfolio Value</div>
            <div className="text-lg font-mono tabular-nums text-primary">{formatINR(data.portfolio_value)}</div>
          </div>
        </div>
      </CardContent>
    </Card>
  );
}

function StressTestCards() {
  const { data, isLoading } = useQuery({
    queryKey: ["risk", "stress"],
    queryFn: () => riskApi.runStressTest(),
  });

  if (isLoading) return <Card><CardContent className="py-8 text-center text-sm text-muted-foreground">Running stress tests...</CardContent></Card>;
  if (!data || data.results.length === 0) {
    return <Card><CardContent className="py-8 text-center text-sm text-muted-foreground">No stress test scenarios available.</CardContent></Card>;
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle className="text-sm font-medium">Stress Test Scenarios</CardTitle>
      </CardHeader>
      <CardContent className="space-y-2">
        {data.results.map((r) => (
          <div key={r.scenario_name} className="flex items-center justify-between rounded-lg bg-muted/50 px-3 py-2">
            <span className="text-sm">{r.scenario_name}</span>
            <div className="text-right">
              <span className={cn("text-sm font-mono tabular-nums", r.impact < 0 ? "text-loss" : "text-profit")}>
                {formatINR(r.impact)}
              </span>
              <span className="ml-2 text-xs text-muted-foreground">({r.impact_pct.toFixed(1)}%)</span>
            </div>
          </div>
        ))}
      </CardContent>
    </Card>
  );
}

function ConcentrationPanel() {
  const { data, isLoading } = useQuery({
    queryKey: ["risk", "concentration"],
    queryFn: () => riskApi.getConcentration(),
  });

  if (isLoading) return <Card><CardContent className="py-8 text-center text-sm text-muted-foreground">Checking concentration...</CardContent></Card>;
  if (!data) return null;

  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-2 text-sm font-medium">
          <PieChart className="h-4 w-4 text-primary" /> Concentration
        </CardTitle>
      </CardHeader>
      <CardContent>
        <div className="mb-3 flex items-center gap-2 text-sm">
          <span className="text-muted-foreground">HHI:</span>
          <span className="font-mono tabular-nums">{data.hhi.toFixed(0)}</span>
          {data.is_concentrated && (
            <Badge variant="outline" className="text-amber-400 border-amber-400/50">Concentrated</Badge>
          )}
        </div>
        {data.entries.length > 0 && (
          <div className="space-y-1.5">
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
          </div>
        )}
      </CardContent>
    </Card>
  );
}

function CorrelationPanel() {
  const { data, isLoading } = useQuery({
    queryKey: ["risk", "correlations"],
    queryFn: () => riskApi.getCorrelations(),
  });

  if (isLoading) return <Card><CardContent className="py-8 text-center text-sm text-muted-foreground">Computing correlations...</CardContent></Card>;
  if (!data) return null;

  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-2 text-sm font-medium">
          <Activity className="h-4 w-4 text-profit" /> Correlations
        </CardTitle>
      </CardHeader>
      <CardContent>
        <div className="mb-3 text-sm text-muted-foreground">
          High correlation pairs: <span className="font-medium text-amber-400">{data.high_correlation_count}</span>
        </div>
        {data.pairs.length > 0 && (
          <div className="space-y-1.5">
            {data.pairs.slice(0, 10).map((p, i) => (
              <div key={i} className="flex items-center justify-between text-sm">
                <span>{p.symbol_a} / {p.symbol_b}</span>
                <span className={cn("font-mono tabular-nums", Math.abs(p.correlation) > 0.7 ? "text-amber-400" : "text-muted-foreground")}>
                  {p.correlation.toFixed(3)}
                </span>
              </div>
            ))}
          </div>
        )}
      </CardContent>
    </Card>
  );
}

export default function RiskPage() {
  return (
    <div className="space-y-6">
      <h1 className="flex items-center gap-2 text-2xl font-semibold">
        <Shield className="h-6 w-6" /> Risk Management
      </h1>

      <KillSwitchBanner />
      <Separator />

      <div className="grid gap-6 lg:grid-cols-2">
        <VaRDashboard />
        <StressTestCards />
        <ConcentrationPanel />
        <CorrelationPanel />
      </div>
    </div>
  );
}
