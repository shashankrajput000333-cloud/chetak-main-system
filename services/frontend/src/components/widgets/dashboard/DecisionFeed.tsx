import { useCallback, useEffect, useRef, useState } from "react";
import { ScrollArea } from "@/components/ui/scroll-area";
import { useWebSocket } from "@/hooks/useWebSocket";
import { formatISTTime } from "@/lib/formatters";
import { cn } from "@/lib/utils";

type DecisionType = "trade" | "regime" | "alert" | "info" | "risk" | "ml";

interface DecisionEntry {
  id: string;
  timestamp: string | number;
  type: DecisionType;
  message: string;
  details?: {
    indicators?: Record<string, number>;
    ml_score?: number;
    risk_checks?: string[];
    sizing?: string;
    strategy?: string;
    confidence?: number;
  };
}

const TYPE_STYLES: Record<DecisionType, { icon: string; color: string }> = {
  trade: { icon: "\u2192", color: "text-[var(--color-primary)]" },
  regime: { icon: "\u25CF", color: "text-[var(--color-warn)]" },
  alert: { icon: "\u26A0", color: "text-[var(--color-loss)]" },
  info: { icon: "\u2139", color: "text-[var(--color-text-secondary)]" },
  risk: { icon: "\u26A1", color: "text-[var(--color-loss)]" },
  ml: { icon: "\u2699", color: "text-[var(--color-primary)]" },
};

const MAX_ENTRIES = 100;

function DecisionItem({
  entry,
  isExpanded,
  onToggle,
}: {
  entry: DecisionEntry;
  isExpanded: boolean;
  onToggle: () => void;
}) {
  const style = TYPE_STYLES[entry.type] ?? TYPE_STYLES.info;

  return (
    <div
      className={cn(
        "px-3 py-2 border-b border-[var(--color-surface-3)]",
        "hover:bg-[rgba(255,255,255,0.03)] cursor-pointer",
        "animate-fade-in",
      )}
      onClick={onToggle}
      data-testid={`decision-entry-${entry.id}`}
    >
      <div className="flex items-start gap-2">
        <span className={cn("text-xs shrink-0 mt-0.5", style.color)}>
          {style.icon}
        </span>
        <div className="min-w-0 flex-1">
          <div className="flex items-baseline gap-2">
            <span className="font-mono text-[10px] text-[var(--color-text-muted)] shrink-0">
              {formatISTTime(entry.timestamp)}
            </span>
            <span className="text-xs text-[var(--color-text-primary)] break-words">
              {entry.message}
            </span>
          </div>

          {isExpanded && entry.details && (
            <div className="mt-2 pl-2 border-l-2 border-[var(--color-surface-3)] text-[10px] space-y-1">
              {entry.details.strategy && (
                <div>
                  <span className="text-[var(--color-text-muted)]">Strategy: </span>
                  <span className="text-[var(--color-text-secondary)]">
                    {entry.details.strategy}
                  </span>
                </div>
              )}
              {entry.details.confidence !== undefined && (
                <div>
                  <span className="text-[var(--color-text-muted)]">Confidence: </span>
                  <span className="font-mono text-[var(--color-text-secondary)]">
                    {(entry.details.confidence * 100).toFixed(1)}%
                  </span>
                </div>
              )}
              {entry.details.ml_score !== undefined && (
                <div>
                  <span className="text-[var(--color-text-muted)]">ML Score: </span>
                  <span className="font-mono text-[var(--color-text-secondary)]">
                    {entry.details.ml_score.toFixed(3)}
                  </span>
                </div>
              )}
              {entry.details.indicators &&
                Object.keys(entry.details.indicators).length > 0 && (
                  <div>
                    <span className="text-[var(--color-text-muted)]">Indicators: </span>
                    <span className="font-mono text-[var(--color-text-secondary)]">
                      {Object.entries(entry.details.indicators)
                        .map(([k, v]) => `${k}=${typeof v === "number" ? v.toFixed(2) : v}`)
                        .join(", ")}
                    </span>
                  </div>
                )}
              {entry.details.risk_checks && entry.details.risk_checks.length > 0 && (
                <div>
                  <span className="text-[var(--color-text-muted)]">Risk: </span>
                  <span className="text-[var(--color-text-secondary)]">
                    {entry.details.risk_checks.join(", ")}
                  </span>
                </div>
              )}
              {entry.details.sizing && (
                <div>
                  <span className="text-[var(--color-text-muted)]">Sizing: </span>
                  <span className="text-[var(--color-text-secondary)]">
                    {entry.details.sizing}
                  </span>
                </div>
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

/**
 * DecisionFeed — Real-time scrolling log of trading decisions and system events.
 * Subscribes to WebSocket "decisions" channel. Auto-scrolls to newest.
 * Maximum 100 entries visible (older entries removed from state).
 */
export function DecisionFeed() {
  const [entries, setEntries] = useState<DecisionEntry[]>([]);
  const [expandedId, setExpandedId] = useState<string | null>(null);
  const scrollRef = useRef<HTMLDivElement>(null);

  const { data: wsData, isConnected } = useWebSocket<DecisionEntry | DecisionEntry[]>("decisions");

  // Append new entries from WebSocket
  useEffect(() => {
    if (!wsData) return;

    const incoming = Array.isArray(wsData) ? wsData : [wsData];

    setEntries((prev) => {
      const updated = [...prev, ...incoming];
      // Keep only the last MAX_ENTRIES
      if (updated.length > MAX_ENTRIES) {
        return updated.slice(updated.length - MAX_ENTRIES);
      }
      return updated;
    });
  }, [wsData]);

  // Auto-scroll to bottom when new entries arrive
  useEffect(() => {
    if (scrollRef.current) {
      const viewport = scrollRef.current.querySelector("[data-slot='scroll-area-viewport']");
      if (viewport) {
        viewport.scrollTop = viewport.scrollHeight;
      }
    }
  }, [entries.length]);

  const handleToggle = useCallback(
    (id: string) => {
      setExpandedId((prev) => (prev === id ? null : id));
    },
    [],
  );

  if (entries.length === 0) {
    return (
      <div
        className="flex flex-col items-center justify-center h-full text-[var(--color-text-muted)] text-sm p-4 gap-2"
        data-testid="decision-feed-empty"
      >
        <span>Waiting for decisions...</span>
        <span className="text-[10px]">
          {isConnected ? "Connected" : "Connecting to WebSocket..."}
        </span>
      </div>
    );
  }

  return (
    <div className="h-full" data-testid="decision-feed" ref={scrollRef}>
      <ScrollArea className="h-full">
        {entries.map((entry) => (
          <DecisionItem
            key={entry.id}
            entry={entry}
            isExpanded={expandedId === entry.id}
            onToggle={() => handleToggle(entry.id)}
          />
        ))}
      </ScrollArea>
    </div>
  );
}
