/**
 * Market Session Timer — shows current NSE session phase with countdown.
 * Phases: PRE-OPEN → NORMAL → CLOSING → POST-MARKET → CLOSED
 */
import { useState, useEffect } from "react";
import { Progress } from "@/components/ui/progress";
import { cn } from "@/lib/utils";

type SessionPhase =
  | "pre-open"
  | "normal"
  | "closing"
  | "post-market"
  | "closed";

interface PhaseConfig {
  label: string;
  color: string;
  dotColor: string;
  pulse: boolean;
}

const PHASE_CONFIG: Record<SessionPhase, PhaseConfig> = {
  "pre-open": { label: "PRE-OPEN", color: "text-warn", dotColor: "bg-warn", pulse: true },
  normal: { label: "MARKET OPEN", color: "text-profit", dotColor: "bg-profit", pulse: true },
  closing: { label: "CLOSING", color: "text-warn", dotColor: "bg-warn", pulse: true },
  "post-market": { label: "POST-MARKET", color: "text-info", dotColor: "bg-info", pulse: false },
  closed: { label: "CLOSED", color: "text-loss", dotColor: "bg-loss", pulse: false },
};

// IST session times (hour, minute)
const SESSIONS: { phase: SessionPhase; start: [number, number]; end: [number, number] }[] = [
  { phase: "pre-open", start: [9, 0], end: [9, 15] },
  { phase: "normal", start: [9, 15], end: [15, 20] },
  { phase: "closing", start: [15, 20], end: [15, 30] },
  { phase: "post-market", start: [15, 30], end: [16, 0] },
];

function getISTTime(): { hours: number; minutes: number; seconds: number; isWeekend: boolean } {
  const now = new Date();
  const ist = new Date(now.toLocaleString("en-US", { timeZone: "Asia/Kolkata" }));
  return {
    hours: ist.getHours(),
    minutes: ist.getMinutes(),
    seconds: ist.getSeconds(),
    isWeekend: ist.getDay() === 0 || ist.getDay() === 6,
  };
}

function getCurrentPhase(): { phase: SessionPhase; progress: number; nextTransition: string } {
  const { hours, minutes, seconds, isWeekend } = getISTTime();
  if (isWeekend) {
    return { phase: "closed", progress: 0, nextTransition: "Mon 09:00" };
  }

  const totalMins = hours * 60 + minutes + seconds / 60;

  for (const session of SESSIONS) {
    const startMins = session.start[0] * 60 + session.start[1];
    const endMins = session.end[0] * 60 + session.end[1];

    if (totalMins >= startMins && totalMins < endMins) {
      const elapsed = totalMins - startMins;
      const duration = endMins - startMins;
      const nextH = Math.floor(endMins / 60);
      const nextM = Math.round(endMins % 60);
      return {
        phase: session.phase,
        progress: (elapsed / duration) * 100,
        nextTransition: `${nextH.toString().padStart(2, "0")}:${nextM.toString().padStart(2, "0")}`,
      };
    }
  }

  return { phase: "closed", progress: 0, nextTransition: "09:00" };
}

export function MarketSessionTimer({ className }: { className?: string }) {
  const [state, setState] = useState(getCurrentPhase);

  useEffect(() => {
    const id = setInterval(() => setState(getCurrentPhase()), 1_000);
    return () => clearInterval(id);
  }, []);

  const config = PHASE_CONFIG[state.phase];

  return (
    <div className={cn("space-y-1.5", className)}>
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-1.5">
          <span
            className={cn(
              "h-2 w-2 rounded-full",
              config.dotColor,
              config.pulse && "animate-pulse",
            )}
          />
          <span className={cn("text-xs font-semibold", config.color)}>
            {config.label}
          </span>
        </div>
        <span className="font-mono text-[10px] text-muted-foreground">
          Next: {state.nextTransition}
        </span>
      </div>
      {state.phase !== "closed" && (
        <Progress value={state.progress} className="h-1" />
      )}
    </div>
  );
}
