import { useState, useEffect } from "react";
import { useConnectionStore } from "@/stores/connection.store";
import { getMarketSession, secondsToMarketClose } from "@/lib/constants";
import { formatISTTime } from "@/lib/formatters";
import { cn } from "@/lib/utils";

interface StatusDot {
  label: string;
  status: "healthy" | "degraded" | "down";
}

export function StatusBar() {
  const wsStatus = useConnectionStore((s) => s.status);
  const [now, setNow] = useState(new Date());
  const session = getMarketSession(now);
  const remaining = secondsToMarketClose(now);

  useEffect(() => {
    const timer = setInterval(() => setNow(new Date()), 1000);
    return () => clearInterval(timer);
  }, []);

  // Format countdown HH:MM:SS
  const hours = Math.floor(remaining / 3600);
  const mins = Math.floor((remaining % 3600) / 60);
  const secs = remaining % 60;
  const countdown = `${String(hours).padStart(2, "0")}:${String(mins).padStart(2, "0")}:${String(secs).padStart(2, "0")}`;

  // Service status dots — WS is live, others placeholder until wired
  const services: StatusDot[] = [
    { label: "WS", status: wsStatus === "connected" ? "healthy" : wsStatus === "reconnecting" ? "degraded" : "down" },
    { label: "Redis", status: "healthy" },
    { label: "DB", status: "healthy" },
    { label: "Kafka", status: "healthy" },
    { label: "Broker", status: "healthy" },
  ];

  const dotColor = {
    healthy: "bg-[var(--color-success)]",
    degraded: "bg-[var(--color-warn)]",
    down: "bg-[var(--color-error)]",
  };

  const sessionLabels = {
    "pre-market": "Pre-Market",
    open: "NSE: Open",
    "post-market": "Post-Market",
    closed: "NSE: Closed",
  };

  return (
    <footer
      data-testid="statusbar"
      className="flex items-center justify-between h-[var(--statusbar-h)] px-3 text-xs bg-[var(--color-surface-1)] border-t border-[var(--color-border)] text-[var(--color-text-muted)]"
    >
      {/* Left: Service dots */}
      <div className="flex items-center gap-4">
        {services.map((svc) => (
          <span key={svc.label} className="flex items-center gap-1.5">
            <span
              className={cn("w-1.5 h-1.5 rounded-full", dotColor[svc.status])}
              data-testid={`status-${svc.label.toLowerCase()}`}
            />
            <span>{svc.label}</span>
          </span>
        ))}
      </div>

      {/* Right: Session, countdown, time */}
      <div className="flex items-center gap-4">
        <span>{sessionLabels[session]}</span>
        {session === "open" && (
          <span className="font-mono text-[var(--color-text-secondary)]" data-testid="session-countdown">
            {countdown}
          </span>
        )}
        <span className="font-mono" data-testid="ist-clock">IST {formatISTTime(now)}</span>
        <span className="px-1.5 py-0.5 rounded text-[9px] font-mono bg-[var(--color-primary-muted)] text-[var(--color-primary)]">
          Chetak v4.1
        </span>
      </div>
    </footer>
  );
}
