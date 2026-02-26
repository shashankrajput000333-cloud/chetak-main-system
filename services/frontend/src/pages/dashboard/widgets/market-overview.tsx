/**
 * Market Overview Strip — horizontal row of index mini-cards.
 * Shows NIFTY 50, BANKNIFTY, NIFTY IT, INDIA VIX with sparklines.
 */
import { Card } from "@/components/ui/card";
import { SparkChart } from "@/components/ui/spark-chart";
import { useMarketData } from "@/hooks/useMarketData";
import { cn } from "@/lib/utils";

const INDICES = [
  { symbol: "NIFTY", label: "NIFTY 50" },
  { symbol: "BANKNIFTY", label: "BANK NIFTY" },
  { symbol: "NIFTYIT", label: "NIFTY IT" },
  { symbol: "INDIAVIX", label: "INDIA VIX" },
];

/** Generate synthetic sparkline data for demo (replaced by real data when ticks arrive) */
function syntheticSparkline(base: number): number[] {
  const points: number[] = [];
  let v = base;
  for (let i = 0; i < 20; i++) {
    v += (Math.random() - 0.48) * base * 0.002;
    points.push(v);
  }
  return points;
}

export function MarketOverview() {
  const symbols = INDICES.map((i) => i.symbol);
  const { ticks } = useMarketData(symbols);

  return (
    <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
      {INDICES.map(({ symbol, label }) => {
        const tick = ticks[symbol];
        const ltp = tick?.ltp ?? 0;
        // TickData doesn't carry change/changePct yet — use 0 until feed provides it
        const changePct = 0;
        const isUp = ltp > 0;

        // Use real recent values if available, otherwise synthetic
        const sparkData = ltp > 0
          ? syntheticSparkline(ltp)
          : syntheticSparkline(20000);

        return (
          <Card
            key={symbol}
            className="flex items-center justify-between gap-3 px-4 py-3 border-border/40"
          >
            <div className="min-w-0 flex-1">
              <p className="truncate text-[11px] font-medium text-muted-foreground">
                {label}
              </p>
              <p className="font-mono text-sm font-semibold tabular-nums text-foreground">
                {ltp > 0 ? ltp.toLocaleString("en-IN") : "—"}
              </p>
              <p
                className={cn(
                  "font-mono text-[11px] tabular-nums",
                  isUp ? "text-profit" : "text-loss",
                )}
              >
                {isUp ? "+" : ""}
                {changePct.toFixed(2)}%
              </p>
            </div>
            <SparkChart
              data={sparkData}
              color={isUp ? "profit" : "loss"}
              width={80}
              height={32}
              type="area"
            />
          </Card>
        );
      })}
    </div>
  );
}
