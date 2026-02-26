/**
 * BadgeDelta — delta badge with trend arrow.
 * Adapted from Tremor pattern (copy-paste, pure Tailwind).
 */
import { TrendingUp, TrendingDown, Minus } from "lucide-react";
import { cn } from "@/lib/utils";

type DeltaType = "increase" | "decrease" | "unchanged";

interface BadgeDeltaProps {
  value: string;
  deltaType?: DeltaType;
  className?: string;
}

const DELTA_CONFIG: Record<
  DeltaType,
  { icon: typeof TrendingUp; bg: string; text: string }
> = {
  increase: {
    icon: TrendingUp,
    bg: "bg-profit/15",
    text: "text-profit",
  },
  decrease: {
    icon: TrendingDown,
    bg: "bg-loss/15",
    text: "text-loss",
  },
  unchanged: {
    icon: Minus,
    bg: "bg-muted",
    text: "text-muted-foreground",
  },
};

export function BadgeDelta({
  value,
  deltaType = "unchanged",
  className,
}: BadgeDeltaProps) {
  const config = DELTA_CONFIG[deltaType];
  const Icon = config.icon;

  return (
    <span
      className={cn(
        "inline-flex items-center gap-1 rounded-md px-1.5 py-0.5 text-xs font-medium",
        config.bg,
        config.text,
        className,
      )}
    >
      <Icon className="h-3 w-3" />
      {value}
    </span>
  );
}
