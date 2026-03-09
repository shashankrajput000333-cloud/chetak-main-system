import { useState, useEffect } from "react";
import { useConnectionStore } from "@/stores/connection.store";
import { useTradingStore } from "@/stores/trading.store";
import { getMarketSession } from "@/lib/constants";
import { formatISTTime } from "@/lib/formatters";
import { cn } from "@/lib/utils";

export function StatusBar() {
  const status = useConnectionStore((s) => s.status);
  const killSwitch = useTradingStore((s) => s.killSwitch);
  const [now, setNow] = useState(new Date());
  const session = getMarketSession(now);

  useEffect(() => {
    const timer = setInterval(() => setNow(new Date()), 1000);
    return () => clearInterval(timer);
  }, []);

  const statusColors = {
    connected: "bg-[var(--color-success)]",
    disconnected: "bg-[var(--color-error)]",
    reconnecting: "bg-[var(--color-warn)]",
  };

  const sessionLabels = {
    "pre-market": "Pre-Market",
    open: "NSE: Open 09:15-15:30",
    "post-market": "Post-Market",
    closed: "NSE: Closed",
  };

  return (
    <div className="flex items-center justify-between h-6 px-3 text-xs bg-[var(--color-surface-1)] border-t border-[var(--color-border)] text-[var(--color-text-secondary)]">
      <div className="flex items-center gap-4">
        <span className="flex items-center gap-1.5">
          <span className={cn("w-2 h-2 rounded-full", statusColors[status])} />
          {status === "connected" ? "Connected" : status === "reconnecting" ? "Reconnecting..." : "Disconnected"}
        </span>
        <span>{sessionLabels[session]}</span>
        {killSwitch.triggered && (
          <span className="text-[var(--color-error)] font-medium">KILL SWITCH ACTIVE</span>
        )}
      </div>
      <div className="flex items-center gap-4">
        <span className="font-mono">IST {formatISTTime(now)}</span>
        <span>v2</span>
      </div>
    </div>
  );
}
