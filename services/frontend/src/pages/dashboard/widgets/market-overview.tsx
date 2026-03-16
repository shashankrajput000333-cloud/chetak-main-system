/**
 * Market Overview Strip — horizontal row of index mini-cards.
 * Shows NIFTY 50, BANKNIFTY, NIFTY IT, INDIA VIX with live sparklines.
 *
 * Tracks session-open price per symbol (first tick seen), accumulates
 * last 20 LTP values for real sparklines, and flashes on tick changes.
 */
import { useRef, useMemo } from "react";
import { Card } from "@/components/ui/card";
import { SparkChart } from "@/components/ui/spark-chart";
import { useMarketData } from "@/hooks/useMarketData";
import { usePriceFlash } from "@/hooks/usePriceFlash";
import { cn } from "@/lib/utils";

const INDICES = [
  { symbol: "NIFTY", label: "NIFTY 50" },
  { symbol: "BANKNIFTY", label: "BANK NIFTY" },
  { symbol: "NIFTYIT", label: "NIFTY IT" },
  { symbol: "INDIAVIX", label: "INDIA VIX" },
];

const MAX_SPARK_POINTS = 20;

/** Generate synthetic sparkline data for demo (before real ticks arrive) */
function syntheticSparkline(base: number): number[] {
  const points: number[] = [];
  let v = base;
  for (let i = 0; i < MAX_SPARK_POINTS; i++) {
    v += (Math.random() - 0.48) * base * 0.002;
    points.push(v);
  }
  return points;
}

export function MarketOverview() {
  const symbols = INDICES.map((i) => i.symbol);
  const { ticks } = useMarketData(symbols);

  // Track session-open price (first tick seen) and sparkline history per symbol
  const sessionOpenRef = useRef<Map<string, number>>(new Map());
  const sparkHistoryRef = useRef<Map<string, number[]>>(new Map());

  // Price flash — detect uptick/downtick per symbol
  const flashItems = useMemo(
    () => INDICES.map(({ symbol }) => ({ key: symbol, value: ticks[symbol]?.ltp ?? 0 })),
    [ticks],
  );
  const flashMap = usePriceFlash(flashItems);

  return (
    <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
      {INDICES.map(({ symbol, label }) => {
        const tick = ticks[symbol];
        const ltp = tick?.ltp ?? 0;

        // Record first-seen price as session open
        if (ltp > 0 && !sessionOpenRef.current.has(symbol)) {
          sessionOpenRef.current.set(symbol, ltp);
        }

        // Accumulate sparkline history
        if (ltp > 0) {
          const history = sparkHistoryRef.current.get(symbol) ?? [];
          if (history.length === 0 || history[history.length - 1] !== ltp) {
            const updated = [...history, ltp].slice(-MAX_SPARK_POINTS);
            sparkHistoryRef.current.set(symbol, updated);
          }
        }

        const openPrice = sessionOpenRef.current.get(symbol);
        const changePct = openPrice && openPrice > 0
          ? ((ltp - openPrice) / openPrice) * 100
          : 0;
        const isUp = changePct >= 0;

        // Use real accumulated history when available, otherwise synthetic
        const realHistory = sparkHistoryRef.current.get(symbol);
        const sparkData = realHistory && realHistory.length >= 2
          ? realHistory
          : syntheticSparkline(ltp > 0 ? ltp : 20000);

        // Price flash direction for this symbol
        const flash = flashMap.get(symbol);

        return (
          <Card
            key={symbol}
            className={cn(
              "flex items-center justify-between gap-3 px-4 py-3 border-border/40 transition-colors",
              flash === "up" && "flash-up",
              flash === "down" && "flash-down",
            )}
          >
            <div className="min-w-0 flex-1">
              <p className="truncate text-[11px] font-medium text-muted-foreground">
                {label}
              </p>
              <p
                className={cn(
                  "font-mono-price text-sm font-semibold tabular-nums",
                  flash === "up" && "text-profit",
                  flash === "down" && "text-loss",
                  !flash && "text-foreground",
                )}
              >
                {ltp > 0 ? ltp.toLocaleString("en-IN") : "\u2014"}
              </p>
              <p
                className={cn(
                  "font-mono-price text-[11px] tabular-nums",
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
