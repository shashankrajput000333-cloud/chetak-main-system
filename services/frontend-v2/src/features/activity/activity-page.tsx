import { useState } from "react";
import { useTradingStore } from "@/stores/trading.store";
import { formatISTTime, formatTimeAgo } from "@/lib/formatters";
import { cn } from "@/lib/utils";
import { Badge } from "@/components/ui/badge";
import { Input } from "@/components/ui/input";
import { EmptyState } from "@/components/feedback/empty-state";
import type { ActivityEvent } from "@/types/ui";
import { Activity, ArrowUpCircle, ArrowDownCircle, AlertTriangle, Zap, Radio } from "lucide-react";

const EVENT_ICONS: Record<string, React.ReactNode> = {
  signal: <Zap size={14} className="text-[var(--color-info)]" />,
  order: <ArrowUpCircle size={14} className="text-[var(--color-primary)]" />,
  fill: <ArrowDownCircle size={14} className="text-[var(--color-profit)]" />,
  risk_event: <AlertTriangle size={14} className="text-[var(--color-warn)]" />,
  strategy_status: <Radio size={14} className="text-[var(--color-text-secondary)]" />,
  system: <Activity size={14} className="text-[var(--color-text-muted)]" />,
};

const EVENT_TYPE_LABELS: Record<string, string> = {
  signal: "Signal",
  order: "Order",
  fill: "Fill",
  risk_event: "Risk",
  regime_change: "Regime",
  strategy_status: "Strategy",
  system: "System",
};

type FilterType = "all" | "signal" | "order" | "fill" | "risk_event" | "strategy_status";

function EventRow({ event }: { event: ActivityEvent }) {
  return (
    <div className="flex items-start gap-3 px-4 py-2.5 hover:bg-[var(--color-surface-2)] border-b border-[var(--color-border)] animate-fade-in">
      <div className="mt-0.5">
        {EVENT_ICONS[event.type] ?? EVENT_ICONS.system}
      </div>
      <div className="flex-1 min-w-0">
        <p className="text-sm text-[var(--color-text-primary)]">{event.message}</p>
        <div className="flex items-center gap-2 mt-0.5">
          <Badge variant="outline" className="text-[10px] px-1.5 py-0">
            {EVENT_TYPE_LABELS[event.type] ?? event.type}
          </Badge>
          {event.symbol && (
            <span className="text-xs text-[var(--color-text-muted)] font-mono">{event.symbol}</span>
          )}
          {event.strategy_id && (
            <span className="text-xs text-[var(--color-text-muted)]">{event.strategy_id}</span>
          )}
        </div>
      </div>
      <div className="flex flex-col items-end text-xs text-[var(--color-text-muted)] whitespace-nowrap">
        <span className="font-mono">{formatISTTime(event.timestamp)}</span>
        <span>{formatTimeAgo(event.timestamp)}</span>
      </div>
    </div>
  );
}

export default function ActivityPage() {
  const activityLog = useTradingStore((s) => s.activityLog);
  const [filter, setFilter] = useState<FilterType>("all");
  const [search, setSearch] = useState("");

  const filtered = activityLog.filter((event) => {
    if (filter !== "all" && event.type !== filter) return false;
    if (search && !event.message.toLowerCase().includes(search.toLowerCase())) return false;
    return true;
  });

  const filterButtons: { label: string; value: FilterType }[] = [
    { label: "All", value: "all" },
    { label: "Signals", value: "signal" },
    { label: "Orders", value: "order" },
    { label: "Fills", value: "fill" },
    { label: "Risk", value: "risk_event" },
    { label: "Strategy", value: "strategy_status" },
  ];

  return (
    <div className="flex flex-col h-full">
      {/* Toolbar */}
      <div className="flex items-center gap-3 p-4 border-b border-[var(--color-border)]">
        <h1 className="text-lg font-semibold text-[var(--color-text-primary)] mr-4">Activity Log</h1>
        <div className="flex items-center gap-1">
          {filterButtons.map((btn) => (
            <button
              key={btn.value}
              onClick={() => setFilter(btn.value)}
              className={cn(
                "px-2.5 py-1 text-xs rounded-md transition-colors",
                filter === btn.value
                  ? "bg-[var(--color-primary)] text-white"
                  : "text-[var(--color-text-secondary)] hover:bg-[var(--color-surface-3)]",
              )}
            >
              {btn.label}
            </button>
          ))}
        </div>
        <Input
          placeholder="Search events..."
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          className="w-48 h-7 text-xs ml-auto"
        />
        <span className="text-xs text-[var(--color-text-muted)]">
          {filtered.length} events
        </span>
      </div>

      {/* Event list */}
      <div className="flex-1 overflow-auto">
        {filtered.length === 0 ? (
          <EmptyState
            title="No activity yet"
            description="System events will appear here as strategies generate signals, orders, and fills"
            icon={<Activity size={32} />}
          />
        ) : (
          filtered.map((event) => <EventRow key={event.id} event={event} />)
        )}
      </div>
    </div>
  );
}
