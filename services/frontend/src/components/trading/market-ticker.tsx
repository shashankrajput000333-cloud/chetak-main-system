/**
 * Market Ticker — compact inline strip showing index prices.
 * Rendered inside the global header bar, not as a dashboard widget.
 */
import { useMarketData } from "@/hooks/useMarketData";
import { cn } from "@/lib/utils";

const INDICES = [
  { symbol: "NIFTY", label: "NIFTY" },
  { symbol: "BANKNIFTY", label: "BNIFTY" },
  { symbol: "NIFTYIT", label: "IT" },
  { symbol: "INDIAVIX", label: "VIX" },
];

export function MarketTicker() {
  const symbols = INDICES.map((i) => i.symbol);
  const { ticks } = useMarketData(symbols);

  return (
    <div className="flex items-center gap-3 overflow-hidden">
      {INDICES.map(({ symbol, label }) => {
        const tick = ticks[symbol];
        const ltp = tick?.ltp ?? 0;
        const hasData = ltp > 0;

        return (
          <div key={symbol} className="flex items-center gap-1.5 whitespace-nowrap">
            <span className="text-[10px] font-medium text-muted-foreground">
              {label}
            </span>
            <span
              className={cn(
                "font-mono text-[11px] font-semibold tabular-nums",
                hasData ? "text-foreground" : "text-muted-foreground",
              )}
            >
              {hasData ? ltp.toLocaleString("en-IN") : "—"}
            </span>
          </div>
        );
      })}
    </div>
  );
}
