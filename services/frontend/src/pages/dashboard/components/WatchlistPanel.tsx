import { useState, useMemo } from "react";
import { Card, Input, Button } from "@/components/ui";
import { Plus, X } from "lucide-react";
import { clsx } from "clsx";
import { useMarketData } from "@/hooks/useMarketData";
import { useMarketStore } from "@/stores/marketStore";

const DEFAULT_SYMBOLS = [
  "RELIANCE",
  "TCS",
  "INFY",
  "HDFCBANK",
  "ICICIBANK",
  "SBIN",
  "WIPRO",
  "BAJFINANCE",
];

export default function WatchlistPanel() {
  const [symbols, setSymbols] = useState<string[]>(DEFAULT_SYMBOLS);
  const [newSymbol, setNewSymbol] = useState("");

  // Subscribe to live ticks for all watchlist symbols
  useMarketData(symbols);

  const ticks = useMarketStore((s) => s.ticks);

  const watchlistItems = useMemo(
    () =>
      symbols.map((sym) => {
        const tick = ticks.get(sym);
        return {
          symbol: sym,
          ltp: tick?.ltp ?? 0,
          change: 0, // change % is derived from tick stream; 0 when no history
          hasLiveData: !!tick,
        };
      }),
    [symbols, ticks],
  );

  const handleAddSymbol = () => {
    const sym = newSymbol.trim().toUpperCase();
    if (sym && !symbols.includes(sym)) {
      setSymbols((prev) => [...prev, sym]);
    }
    setNewSymbol("");
  };

  const handleRemoveSymbol = (sym: string) => {
    setSymbols((prev) => prev.filter((s) => s !== sym));
  };

  return (
    <Card title="Watchlist">
      {/* Add symbol input */}
      <div className="mb-3 flex gap-2">
        <Input
          value={newSymbol}
          onChange={(e) => setNewSymbol(e.target.value.toUpperCase())}
          placeholder="Add symbol..."
          className="text-sm"
          onKeyDown={(e) => e.key === "Enter" && handleAddSymbol()}
        />
        <Button
          variant="ghost"
          size="sm"
          onClick={handleAddSymbol}
          disabled={!newSymbol.trim()}
          aria-label="Add symbol"
        >
          <Plus className="h-4 w-4" />
        </Button>
      </div>

      <div className="max-h-[400px] overflow-y-auto">
        {watchlistItems.map((item) => (
          <div
            key={item.symbol}
            className="group flex items-center justify-between border-b border-slate-700/50 py-2.5 last:border-0"
          >
            <div className="flex items-center gap-2">
              <span className="font-medium text-slate-200 text-sm">
                {item.symbol}
              </span>
              {!item.hasLiveData && (
                <span className="text-[10px] text-slate-500">offline</span>
              )}
            </div>
            <div className="flex items-center gap-3">
              <span className="font-mono-price text-sm text-slate-300">
                {item.ltp > 0
                  ? item.ltp.toLocaleString("en-IN", {
                      minimumFractionDigits: 2,
                      maximumFractionDigits: 2,
                    })
                  : "—"}
              </span>
              <span
                className={clsx(
                  "font-mono-price text-sm font-medium min-w-[52px] text-right",
                  item.change > 0
                    ? "text-emerald-500"
                    : item.change < 0
                      ? "text-red-500"
                      : "text-slate-500",
                )}
              >
                {item.change !== 0
                  ? `${item.change >= 0 ? "+" : ""}${item.change.toFixed(2)}%`
                  : "—"}
              </span>
              <button
                className="opacity-0 group-hover:opacity-100 transition-opacity text-slate-500 hover:text-red-400"
                onClick={() => handleRemoveSymbol(item.symbol)}
                aria-label={`Remove ${item.symbol}`}
              >
                <X className="h-3.5 w-3.5" />
              </button>
            </div>
          </div>
        ))}

        {watchlistItems.length === 0 && (
          <p className="py-6 text-center text-sm text-slate-500">
            Add symbols to your watchlist
          </p>
        )}
      </div>
    </Card>
  );
}
