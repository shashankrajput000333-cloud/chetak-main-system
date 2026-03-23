import { cn } from "@/lib/utils";
import { Button } from "@/components/ui/button";
import { ShieldAlert, Loader2 } from "lucide-react";

interface KillSwitchButtonProps {
  isActive: boolean;
  onToggle: () => void;
  loading?: boolean;
  className?: string;
}

export function KillSwitchButton({
  isActive,
  onToggle,
  loading = false,
  className,
}: KillSwitchButtonProps) {
  return (
    <Button
      variant={isActive ? "destructive" : "outline"}
      size="sm"
      onClick={onToggle}
      disabled={loading}
      className={cn(
        "gap-1.5 font-semibold",
        isActive && "animate-pulse shadow-[0_0_12px_rgba(255,23,68,0.4)]",
        className,
      )}
    >
      {loading ? (
        <Loader2 className="size-4 animate-spin" />
      ) : (
        <ShieldAlert className="size-4" />
      )}
      <span className="hidden sm:inline">
        {isActive ? "KILL ACTIVE" : "KILL SWITCH"}
      </span>
    </Button>
  );
}
