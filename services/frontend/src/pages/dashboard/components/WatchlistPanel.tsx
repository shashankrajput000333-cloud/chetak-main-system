import { useState, useMemo, useRef, useEffect } from "react";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Button } from "@/components/ui/button";
import { ScrollArea } from "@/components/ui/scroll-area";
import { Plus, X, Eye } from "lucide-react";
import { cn } from "@/lib/utils";
import { useMarketData } from "@/hooks/useMarketData";
import { useMarketStore } from "@/stores/marketStore";
import { useUIStore } from "@/stores/uiStore";

const DEFAULT_SYMBOLS = [
  "RELIANCE", "TCS", "INFY", "HDFCBANK",
  "ICICIBANK", "SBIN", "WIPRO", "BAJFINANCE",
];

export default function WatchlistPanel() {
  const [symbols, setSymbols] = useState<string[]>(DEFAULT_SYMBOLS);
  const [newSymbol, setNewSymbol] = useState("");
  const setLinkedSymbol = useUIStore((s) => s.setLinkedSymbol);

  // Flash-on-change tracking
  const prevLtpRef = useRef<Map<string, number>>(new Map());
  const [flashMap, setFlashMap] = useState<Map<string, "up" | "down">>(new Map());

  useMarketData(symbols);
  const ticks = useMarketStore((s) => s.ticks);

  const watchlistItems = useMemo(
    () => symbols.map((sym) => {
      const tick = ticks.get(sym);
      return {
        symbol: sym,
        ltp: tick?.ltp ?? 0,
        change: 0,
        hasLiveData: !!tick,
      };
    }),
    [symbols, ticks],
  );

  // Detect LTP changes and trigger flash
  useEffect(() => {
    const prev = prevLtpRef.current;
    const newFlashes = new Map<string, "up" | "down">();
    for (const item of watchlistItems) {
      const oldLtp = prev.get(item.symbol);
      if (oldLtp !== undefined && oldLtp !== item.ltp && item.ltp > 0) {
        newFlashes.set(item.symbol, item.ltp > oldLtp ? "up" : "down");
      }
      if (item.ltp > 0) prev.set(item.symbol, item.ltp);
    }
    if (newFlashes.size > 0) {
      setFlashMap(newFlashes);
      const timer = setTimeout(() => setFlashMap(new Map()), 600);
      return () => clearTimeout(timer);
    }
  }, [watchlistItems]);

  const handleAdd = () => {
    const sym = newSymbol.trim().toUpperCase();
    if (sym && !symbols.includes(sym)) {
      setSymbols((prev) => [...prev, sym]);
    }
    setNewSymbol("");
  };

  return (
    <Card className="flex h-full flex-col">
      <CardHeader className="flex flex-row items-center justify-between pb-2">
        <CardTitle className="text-sm font-medium text-muted-foreground">
          <Eye className="mr-1.5 inline h-3.5 w-3.5" />
          Watchlist
        </CardTitle>
        <span className="text-xs font-mono text-muted-foreground">{symbols.length}</span>
      </CardHeader>
      <CardContent className="flex flex-1 flex-col gap-2 pt-0">
        {/* Add symbol */}
        <div className="flex gap-1.5">
          <Input
            value={newSymbol}
            onChange={(e) => setNewSymbol(e.target.value.toUpperCase())}
            placeholder="Add symbol..."
            className="h-8 text-sm"
            onKeyDown={(e) => e.key === "Enter" && handleAdd()}
          />
          <Button
            variant="ghost"
            size="icon"
            className="h-8 w-8 shrink-0"
            onClick={handleAdd}
            disabled={!newSymbol.trim()}
          >
            <Plus className="h-3.5 w-3.5" />
          </Button>
        </div>

        {/* Symbol list */}
        <ScrollArea className="flex-1">
          {watchlistItems.map((item) => (
            <div
              key={item.symbol}
              className={cn(
                "group flex cursor-pointer items-center justify-between border-b border-border/30 py-1.5 last:border-0 transition-colors hover:bg-muted/50",
                flashMap.get(item.symbol) === "up" && "flash-up",
                flashMap.get(item.symbol) === "down" && "flash-down",
              )}
              onClick={() => setLinkedSymbol(item.symbol)}
            >
              <div className="flex items-center gap-2">
                <span className="text-sm font-medium">{item.symbol}</span>
                {!item.hasLiveData && (
                  <span className="text-[10px] text-muted-foreground">offline</span>
                )}
              </div>
              <div className="flex items-center gap-2">
                <span className="font-mono text-sm tabular-nums">
                  {item.ltp > 0
                    ? item.ltp.toLocaleString("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 })
                    : "—"}
                </span>
                <span className={cn(
                  "min-w-[44px] text-right font-mono text-xs tabular-nums",
                  item.change > 0 ? "text-profit" : item.change < 0 ? "text-loss" : "text-muted-foreground",
                )}>
                  {item.change !== 0
                    ? `${item.change >= 0 ? "+" : ""}${item.change.toFixed(2)}%`
                    : "—"}
                </span>
                <button
                  className="opacity-0 group-hover:opacity-100 transition-opacity text-muted-foreground hover:text-loss"
                  onClick={() => setSymbols((prev) => prev.filter((s) => s !== item.symbol))}
                  aria-label={`Remove ${item.symbol}`}
                >
                  <X className="h-3 w-3" />
                </button>
              </div>
            </div>
          ))}
          {watchlistItems.length === 0 && (
            <p className="py-6 text-center text-sm text-muted-foreground">
              Add symbols to your watchlist
            </p>
          )}
        </ScrollArea>
      </CardContent>
    </Card>
  );
}
