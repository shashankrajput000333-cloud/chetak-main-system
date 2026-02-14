import { Card } from "@/components/ui";
import { clsx } from "clsx";

const MOCK_WATCHLIST = [
  { symbol: "RELIANCE", ltp: 2456.5, change: 1.23 },
  { symbol: "TCS", ltp: 3890.75, change: -0.45 },
  { symbol: "INFY", ltp: 1567.3, change: 2.1 },
  { symbol: "HDFCBANK", ltp: 1645.2, change: -0.78 },
  { symbol: "ICICIBANK", ltp: 1089.6, change: 0.95 },
  { symbol: "SBIN", ltp: 756.4, change: -1.32 },
  { symbol: "WIPRO", ltp: 445.8, change: 0.67 },
  { symbol: "BAJFINANCE", ltp: 6789.9, change: 1.88 },
];

export default function WatchlistPanel() {
  return (
    <Card title="Watchlist">
      <div className="max-h-[320px] overflow-y-auto">
        {MOCK_WATCHLIST.map((item) => (
          <div
            key={item.symbol}
            className="flex items-center justify-between border-b border-slate-700/50 py-3 last:border-0"
          >
            <span className="font-medium text-slate-200">{item.symbol}</span>
            <div className="flex items-center gap-4">
              <span className="font-mono-price text-sm text-slate-300">
                {item.ltp.toLocaleString("en-IN", {
                  minimumFractionDigits: 2,
                  maximumFractionDigits: 2,
                })}
              </span>
              <span
                className={clsx(
                  "font-mono-price text-sm font-medium",
                  item.change >= 0 ? "text-emerald-500" : "text-red-500"
                )}
              >
                {item.change >= 0 ? "+" : ""}
                {item.change.toFixed(2)}%
              </span>
            </div>
          </div>
        ))}
      </div>
    </Card>
  );
}
