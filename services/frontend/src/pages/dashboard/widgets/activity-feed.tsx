/**
 * Activity Feed Widget — real-time scrolling feed of system events.
 * Subscribes to WebSocket channels for orders, fills, signals, kill switch.
 */
import { useRef, useEffect } from "react";
import {
  ArrowUpRight,
  CheckCircle2,
  XCircle,
  AlertTriangle,
  Zap,
  Clock,
  RefreshCw,
} from "lucide-react";
import { ScrollArea } from "@/components/ui/scroll-area";
import { Badge } from "@/components/ui/badge";
import { formatISTTime } from "@/lib/formatters";
import { cn } from "@/lib/utils";
import { useTradingStore, type ActivityEvent } from "@/stores/tradingStore";

const EVENT_ICONS: Record<string, typeof Zap> = {
  order_placed: ArrowUpRight,
  order_filled: CheckCircle2,
  order_cancelled: XCircle,
  order_rejected: AlertTriangle,
  signal: Zap,
  signal_generated: Zap,
  signal_rejected: XCircle,
  regime_change: RefreshCw,
  anomaly_detected: AlertTriangle,
  kill_switch: AlertTriangle,
  default: Clock,
};

const EVENT_COLORS: Record<string, string> = {
  order_placed: "text-info",
  order_filled: "text-profit",
  order_cancelled: "text-muted-foreground",
  order_rejected: "text-loss",
  signal: "text-primary",
  signal_generated: "text-profit",
  signal_rejected: "text-loss",
  regime_change: "text-primary",
  anomaly_detected: "text-amber-400",
  kill_switch: "text-loss",
  default: "text-muted-foreground",
};

export function ActivityFeed() {
  const activityLog = useTradingStore((s) => s.activityLog);
  const scrollRef = useRef<HTMLDivElement>(null);

  // Auto-scroll to bottom on new events
  useEffect(() => {
    if (scrollRef.current) {
      scrollRef.current.scrollTop = scrollRef.current.scrollHeight;
    }
  }, [activityLog.length]);

  return (
    <div className="flex h-full flex-col">
      {activityLog.length === 0 ? (
        <div className="flex flex-1 items-center justify-center">
          <p className="text-sm text-muted-foreground">
            No activity yet — events will appear as they occur
          </p>
        </div>
      ) : (
        <ScrollArea className="flex-1" ref={scrollRef}>
          <div className="space-y-1 pr-2">
            {activityLog.map((event) => (
              <ActivityItem key={event.id} event={event} />
            ))}
          </div>
        </ScrollArea>
      )}
    </div>
  );
}

function ActivityItem({ event }: { event: ActivityEvent }) {
  const Icon = EVENT_ICONS[event.type] ?? EVENT_ICONS.default;
  const color = EVENT_COLORS[event.type] ?? EVENT_COLORS.default;

  return (
    <div className="flex items-start gap-2 rounded-md px-2 py-1.5 hover:bg-muted/20 transition-colors">
      <Icon className={cn("mt-0.5 h-3.5 w-3.5 shrink-0", color)} />
      <div className="min-w-0 flex-1">
        <div className="flex items-center gap-1.5">
          <span className="text-xs text-foreground">{event.message}</span>
          {event.symbol && (
            <Badge variant="outline" className="h-4 px-1 text-[10px]">
              {event.symbol}
            </Badge>
          )}
        </div>
      </div>
      <span className="shrink-0 font-mono text-[10px] text-muted-foreground/70">
        {formatISTTime(event.timestamp)}
      </span>
    </div>
  );
}
