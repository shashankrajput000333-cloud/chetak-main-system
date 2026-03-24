import { useTradingStore } from "@/stores/trading.store";
import { AlertTriangle } from "lucide-react";

export function KillSwitchBanner() {
  const killSwitch = useTradingStore((s) => s.killSwitch);
  if (!killSwitch.triggered) return null;

  return (
    <div className="flex items-center gap-2 px-4 py-2 bg-[var(--color-loss)] text-white text-sm font-medium animate-pulse">
      <AlertTriangle size={16} />
      <span>KILL SWITCH ACTIVE — All trading halted. Reason: {killSwitch.reason}</span>
    </div>
  );
}
