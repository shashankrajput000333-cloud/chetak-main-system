import { useState, useEffect } from "react";
import { getMarketSession, MARKET_OPEN_HOUR, MARKET_OPEN_MINUTE, MARKET_CLOSE_HOUR, MARKET_CLOSE_MINUTE } from "@/lib/constants";
import { cn } from "@/lib/utils";

export function MarketStatus() {
  const [now, setNow] = useState(new Date());
  const session = getMarketSession(now);

  useEffect(() => {
    const timer = setInterval(() => setNow(new Date()), 1000);
    return () => clearInterval(timer);
  }, []);

  // Calculate time remaining in current session
  const utcMinutes = now.getUTCHours() * 60 + now.getUTCMinutes();
  const istMinutes = utcMinutes + 330;
  const closeMinutes = MARKET_CLOSE_HOUR * 60 + MARKET_CLOSE_MINUTE;
  const openMinutes = MARKET_OPEN_HOUR * 60 + MARKET_OPEN_MINUTE;
  const remaining = session === "open" ? closeMinutes - istMinutes : session === "pre-market" ? openMinutes - istMinutes : 0;
  const remainH = Math.floor(remaining / 60);
  const remainM = remaining % 60;

  const colors = {
    "pre-market": "text-[var(--color-warn)]",
    open: "text-[var(--color-success)]",
    "post-market": "text-[var(--color-info)]",
    closed: "text-[var(--color-text-muted)]",
  };

  return (
    <div className="flex items-center gap-2 text-sm">
      <span className={cn("font-medium", colors[session])}>
        {session === "open" ? "Market Open" : session === "pre-market" ? "Pre-Market" : session === "post-market" ? "Post-Market" : "Closed"}
      </span>
      {remaining > 0 && (
        <span className="text-[var(--color-text-muted)] font-mono text-xs">
          {remainH}h {remainM}m remaining
        </span>
      )}
    </div>
  );
}
