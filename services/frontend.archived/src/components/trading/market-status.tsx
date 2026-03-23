import { useState, useEffect } from "react";
import { cn } from "@/lib/utils";

type Status = "open" | "pre-open" | "closed";

function getMarketStatus(): Status {
  const now = new Date();
  const ist = new Date(
    now.toLocaleString("en-US", { timeZone: "Asia/Kolkata" }),
  );
  const day = ist.getDay();

  // Weekend
  if (day === 0 || day === 6) return "closed";

  const h = ist.getHours();
  const m = ist.getMinutes();
  const time = h * 60 + m;

  if (time >= 9 * 60 + 15 && time < 15 * 60 + 30) return "open";
  if (time >= 9 * 60 && time < 9 * 60 + 15) return "pre-open";
  return "closed";
}

const STATUS_CONFIG: Record<Status, { label: string; dot: string; text: string }> = {
  open: { label: "Market Open", dot: "bg-profit", text: "text-profit" },
  "pre-open": { label: "Pre-Open", dot: "bg-warn", text: "text-warn" },
  closed: { label: "Market Closed", dot: "bg-loss", text: "text-loss" },
};

interface MarketStatusProps {
  className?: string;
}

export function MarketStatus({ className }: MarketStatusProps) {
  const [status, setStatus] = useState<Status>(getMarketStatus);

  useEffect(() => {
    const id = setInterval(() => setStatus(getMarketStatus()), 60_000);
    return () => clearInterval(id);
  }, []);

  const cfg = STATUS_CONFIG[status];

  return (
    <div className={cn("flex items-center gap-1.5 text-xs", className)}>
      <span
        className={cn(
          "size-2 rounded-full",
          cfg.dot,
          status === "open" && "animate-pulse",
        )}
      />
      <span className={cn("font-medium", cfg.text)}>{cfg.label}</span>
    </div>
  );
}
