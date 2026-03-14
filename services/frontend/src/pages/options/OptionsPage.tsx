import { TrendingUp, BarChart3, MessageSquare } from "lucide-react";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { cn } from "@/lib/utils";
import { useOptionsStore } from "@/stores/optionsStore";

function GreeksDisplay() {
  const { greeksResult } = useOptionsStore();

  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-2 text-sm font-medium">
          <MessageSquare className="h-4 w-4" /> Options Greeks
        </CardTitle>
      </CardHeader>
      <CardContent className="space-y-4">
        <p className="text-sm text-muted-foreground">
          Use AI Chat to calculate options Greeks and pricing.
        </p>
        {greeksResult && (
          <div className="grid grid-cols-3 gap-2 text-center md:grid-cols-6">
            {(["delta", "gamma", "theta", "vega", "rho", "price"] as const).map((g) => (
              <div key={g} className="rounded-lg bg-muted/50 p-2">
                <div className="text-xs capitalize text-muted-foreground">{g}</div>
                <div className="font-mono text-sm tabular-nums">{greeksResult[g].toFixed(4)}</div>
              </div>
            ))}
          </div>
        )}
      </CardContent>
    </Card>
  );
}

function PayoffChart() {
  const { payoffResult } = useOptionsStore();

  if (!payoffResult || payoffResult.points.length === 0) {
    return (
      <Card>
        <CardContent className="flex flex-col items-center justify-center py-12 text-muted-foreground">
          <BarChart3 className="mb-2 h-8 w-8 opacity-40" />
          <span className="text-sm">Compute a payoff to see the chart</span>
        </CardContent>
      </Card>
    );
  }

  const maxPnl = Math.max(...payoffResult.points.map((p) => p.pnl));
  const minPnl = Math.min(...payoffResult.points.map((p) => p.pnl));
  const range = maxPnl - minPnl || 1;

  return (
    <Card>
      <CardHeader>
        <CardTitle className="text-sm font-medium">Payoff Diagram</CardTitle>
      </CardHeader>
      <CardContent>
        <div className="flex h-48 items-end gap-px">
          {payoffResult.points.filter((_, i) => i % 4 === 0).map((p, i) => {
            const height = ((p.pnl - minPnl) / range) * 100;
            return (
              <div key={i} className="flex-1" title={`Spot: ₹${p.spot.toFixed(2)} | P&L: ₹${p.pnl.toFixed(2)}`}>
                <div
                  className={cn("w-full rounded-t", p.pnl >= 0 ? "bg-profit" : "bg-loss")}
                  style={{ height: `${Math.max(height, 1)}%` }}
                />
              </div>
            );
          })}
        </div>
        <div className="mt-2 flex justify-between text-xs text-muted-foreground">
          <span>Max Profit: <span className="text-profit">₹{payoffResult.max_profit.toFixed(2)}</span></span>
          <span>Max Loss: <span className="text-loss">₹{payoffResult.max_loss.toFixed(2)}</span></span>
          <span>Breakeven: {payoffResult.breakeven_points.map((b) => `₹${b.toFixed(2)}`).join(", ") || "—"}</span>
        </div>
      </CardContent>
    </Card>
  );
}

export default function OptionsPage() {
  return (
    <div className="space-y-6">
      <h1 className="flex items-center gap-2 text-2xl font-semibold">
        <TrendingUp className="h-6 w-6" /> Options Trading
      </h1>
      <div className="grid gap-6 lg:grid-cols-2">
        <GreeksDisplay />
        <PayoffChart />
      </div>
    </div>
  );
}
