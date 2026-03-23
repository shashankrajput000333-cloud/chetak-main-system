import { useState } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { Activity, Play, Square, Loader2, TrendingUp, BarChart3, AlertTriangle } from "lucide-react";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { cn } from "@/lib/utils";
import { formatINR } from "@/lib/formatters";
import { simulationApi, strategiesApi } from "@/lib/api";
import type { Strategy } from "@/lib/types";

const STRATEGY_TYPES = [
  { value: "ema_crossover", label: "EMA Crossover" },
  { value: "momentum_intraday", label: "Momentum Intraday" },
  { value: "mean_reversion", label: "Mean Reversion" },
  { value: "chartink_920", label: "Chartink 920" },
  { value: "ml_signal", label: "ML Signal" },
];

export default function PaperTradingTab() {
  const queryClient = useQueryClient();
  const [sessionId, setSessionId] = useState<string | null>(null);
  const [sessionActive, setSessionActive] = useState(false);
  const [strategyType, setStrategyType] = useState("");
  const [symbols, setSymbols] = useState("");
  const [initialCapital, setInitialCapital] = useState("100000");

  const { data: strategiesRes } = useQuery({
    queryKey: ["strategies"],
    queryFn: () => strategiesApi.list(),
  });

  const strategies: Strategy[] = strategiesRes?.data ?? [];

  // Poll real status from arena every 3s while session is active
  const { data: statusRes } = useQuery({
    queryKey: ["paper-status", sessionId],
    queryFn: () => simulationApi.getPaperStatus(sessionId!),
    enabled: sessionActive && !!sessionId,
    refetchInterval: sessionActive ? 3000 : false,
  });

  const status = statusRes?.data;

  // Poll real positions from arena every 5s while session is active
  const { data: portfolioRes } = useQuery({
    queryKey: ["paper-portfolio", sessionId],
    queryFn: () => simulationApi.getPaperPortfolio(sessionId!),
    enabled: sessionActive && !!sessionId,
    refetchInterval: sessionActive ? 5000 : false,
  });

  const positions = portfolioRes?.data?.positions ?? [];

  const startMutation = useMutation({
    mutationFn: () =>
      simulationApi.startPaperTrading({
        strategy_name: strategyType,
        symbols: symbols.split(",").map((s) => s.trim()).filter(Boolean),
        initial_capital: parseFloat(initialCapital) || 100000,
      }),
    onSuccess: (res) => {
      const id = res?.data?.session_id;
      if (id) {
        setSessionId(id);
        setSessionActive(true);
      }
    },
  });

  const stopMutation = useMutation({
    mutationFn: (sid: string) => simulationApi.stopPaperTrading(sid),
    onSuccess: () => {
      setSessionActive(false);
      setSessionId(null);
      queryClient.invalidateQueries({ queryKey: ["paper-status"] });
      queryClient.invalidateQueries({ queryKey: ["paper-portfolio"] });
    },
  });

  const totalPnl = status?.total_pnl ?? 0;
  const equity = status?.equity ?? parseFloat(initialCapital || "100000");
  const maxDrawdown = status?.max_drawdown_pct ?? 0;

  return (
    <div className="space-y-6">
      <Card>
        <CardHeader>
          <CardTitle className="text-sm font-medium">Session Control</CardTitle>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <div className="space-y-1.5">
              <Label>Strategy Type</Label>
              <Select value={strategyType} onValueChange={setStrategyType}>
                <SelectTrigger>
                  <SelectValue placeholder="Select strategy" />
                </SelectTrigger>
                <SelectContent>
                  {STRATEGY_TYPES.map((t) => (
                    <SelectItem key={t.value} value={t.value}>{t.label}</SelectItem>
                  ))}
                  {strategies.map((s) => (
                    <SelectItem key={s.strategy_id ?? s.id} value={s.strategy_id ?? s.id}>
                      {s.name}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="paper-symbols">Symbols</Label>
              <Input id="paper-symbols" placeholder="RELIANCE, TCS, INFY" value={symbols} onChange={(e) => setSymbols(e.target.value)} />
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="paper-capital">Initial Capital</Label>
              <Input id="paper-capital" type="number" value={initialCapital} onChange={(e) => setInitialCapital(e.target.value)} />
            </div>
            <div className="flex items-end gap-2">
              <Button
                className="flex-1"
                disabled={sessionActive || !strategyType}
                onClick={() => startMutation.mutate()}
              >
                {startMutation.isPending ? <Loader2 className="mr-1 h-4 w-4 animate-spin" /> : <Play className="mr-1 h-4 w-4" />}
                Start
              </Button>
              <Button
                variant="destructive"
                className="flex-1"
                disabled={!sessionActive || !sessionId}
                onClick={() => sessionId && stopMutation.mutate(sessionId)}
              >
                {stopMutation.isPending ? <Loader2 className="mr-1 h-4 w-4 animate-spin" /> : <Square className="mr-1 h-4 w-4" />}
                Stop
              </Button>
            </div>
          </div>
          <div className="flex items-center gap-3">
            <Badge variant={sessionActive ? "default" : "secondary"}>
              {sessionActive ? "Session Active" : "No Session"}
            </Badge>
            {sessionId && (
              <span className="font-mono text-xs text-muted-foreground">
                ID: {sessionId.slice(0, 12)}...
              </span>
            )}
            {status && sessionActive && (
              <span className="text-xs text-muted-foreground">
                {status.tick_count.toLocaleString()} ticks | {status.signal_count} signals | {status.trade_count} trades
              </span>
            )}
          </div>
        </CardContent>
      </Card>

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-4">
        <Card>
          <CardContent className="py-4">
            <div className="flex items-center gap-2 text-sm text-muted-foreground">
              <Activity className="h-4 w-4" /> Total P&L
            </div>
            <p className={cn("mt-1 text-2xl font-semibold font-mono tabular-nums", totalPnl >= 0 ? "text-profit" : "text-loss")}>
              {formatINR(totalPnl)}
            </p>
          </CardContent>
        </Card>
        <Card>
          <CardContent className="py-4">
            <div className="flex items-center gap-2 text-sm text-muted-foreground">
              <TrendingUp className="h-4 w-4" /> Equity
            </div>
            <p className="mt-1 text-2xl font-semibold font-mono tabular-nums">
              {formatINR(equity)}
            </p>
          </CardContent>
        </Card>
        <Card>
          <CardContent className="py-4">
            <div className="flex items-center gap-2 text-sm text-muted-foreground">
              <BarChart3 className="h-4 w-4" /> Open Positions
            </div>
            <p className="mt-1 text-2xl font-semibold">{status?.open_positions ?? positions.length}</p>
          </CardContent>
        </Card>
        <Card>
          <CardContent className="py-4">
            <div className="flex items-center gap-2 text-sm text-muted-foreground">
              <AlertTriangle className="h-4 w-4" /> Max Drawdown
            </div>
            <p className={cn("mt-1 text-2xl font-semibold font-mono tabular-nums", maxDrawdown > 5 ? "text-loss" : "text-muted-foreground")}>
              {maxDrawdown.toFixed(2)}%
            </p>
          </CardContent>
        </Card>
      </div>

      <Card>
        <CardHeader>
          <CardTitle className="text-sm font-medium">Positions</CardTitle>
        </CardHeader>
        <CardContent>
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Symbol</TableHead>
                <TableHead>Side</TableHead>
                <TableHead className="text-right">Qty</TableHead>
                <TableHead className="text-right">Avg Price</TableHead>
                <TableHead className="text-right">Unrealized P&L</TableHead>
                <TableHead className="text-right">Realized P&L</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {positions.length === 0 ? (
                <TableRow>
                  <TableCell colSpan={6} className="py-8 text-center text-muted-foreground">
                    {sessionActive ? "Waiting for paper trading positions..." : "Start a paper trading session to see virtual positions"}
                  </TableCell>
                </TableRow>
              ) : positions.map((p) => (
                <TableRow key={p.symbol}>
                  <TableCell className="font-medium">{p.symbol}</TableCell>
                  <TableCell>
                    <Badge variant={p.side === "BUY" ? "default" : "destructive"} className="text-xs">
                      {p.side}
                    </Badge>
                  </TableCell>
                  <TableCell className="text-right font-mono">{p.quantity}</TableCell>
                  <TableCell className="text-right font-mono">{formatINR(p.avg_price)}</TableCell>
                  <TableCell className={cn("text-right font-mono", p.unrealized_pnl >= 0 ? "text-profit" : "text-loss")}>
                    {formatINR(p.unrealized_pnl)}
                  </TableCell>
                  <TableCell className={cn("text-right font-mono", p.realized_pnl >= 0 ? "text-profit" : "text-loss")}>
                    {formatINR(p.realized_pnl)}
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </CardContent>
      </Card>
    </div>
  );
}
