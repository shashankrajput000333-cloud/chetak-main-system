import { cn } from "@/lib/utils";
import { useConnectionStore } from "@/stores/connectionStore";
import {
  Tooltip,
  TooltipContent,
  TooltipTrigger,
} from "@/components/ui/tooltip";

const STATUS_MAP = {
  connected: { dot: "bg-profit", label: "Live" },
  reconnecting: { dot: "bg-warn animate-pulse", label: "Reconnecting..." },
  disconnected: { dot: "bg-loss", label: "Disconnected" },
} as const;

interface ConnectionBadgeProps {
  className?: string;
}

export function ConnectionBadge({ className }: ConnectionBadgeProps) {
  const status = useConnectionStore((s) => s.status);
  const cfg = STATUS_MAP[status];

  return (
    <Tooltip delayDuration={0}>
      <TooltipTrigger asChild>
        <div
          className={cn("flex items-center gap-1.5 cursor-default", className)}
          role="status"
          aria-label={`WebSocket: ${cfg.label}`}
        >
          <span className={cn("size-2 rounded-full", cfg.dot)} />
          <span className="text-xs text-muted-foreground hidden sm:inline">
            {cfg.label}
          </span>
        </div>
      </TooltipTrigger>
      <TooltipContent>WebSocket: {cfg.label}</TooltipContent>
    </Tooltip>
  );
}
