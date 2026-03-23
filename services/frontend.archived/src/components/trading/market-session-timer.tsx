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

function formatCountdown(totalSeconds: number): string {
  if (totalSeconds <= 0) return "00:00:00";
  const h = Math.floor(totalSeconds / 3600);
  const m = Math.floor((totalSeconds % 3600) / 60);
  const s = Math.floor(totalSeconds % 60);
  return `${h.toString().padStart(2, "0")}:${m.toString().padStart(2, "0")}:${s.toString().padStart(2, "0")}`;
}

function getCurrentPhase(): { phase: SessionPhase; progress: number; nextTransition: string; countdown: string } {
  const { hours, minutes, seconds, isWeekend } = getISTTime();
  if (isWeekend) {
    return { phase: "closed", progress: 0, nextTransition: "Mon 09:00", countdown: "--:--:--" };
  }

  const totalSecs = hours * 3600 + minutes * 60 + seconds;

  for (const session of SESSIONS) {
    const startSecs = session.start[0] * 3600 + session.start[1] * 60;
    const endSecs = session.end[0] * 3600 + session.end[1] * 60;

    if (totalSecs >= startSecs && totalSecs < endSecs) {
      const elapsed = totalSecs - startSecs;
      const duration = endSecs - startSecs;
      const remaining = endSecs - totalSecs;
      const nextH = Math.floor(endSecs / 3600);
      const nextM = Math.floor((endSecs % 3600) / 60);
      return {
        phase: session.phase,
        progress: (elapsed / duration) * 100,
        nextTransition: `${nextH.toString().padStart(2, "0")}:${nextM.toString().padStart(2, "0")}`,
        countdown: formatCountdown(remaining),
      };
    }
  }

  // Before market opens — countdown to 09:00
  const preMarketSecs = 9 * 3600;
  if (totalSecs < preMarketSecs) {
    return {
      phase: "closed",
      progress: 0,
      nextTransition: "09:00",
      countdown: formatCountdown(preMarketSecs - totalSecs),
    };
  }

  return { phase: "closed", progress: 0, nextTransition: "09:00", countdown: "--:--:--" };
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
        <div className="flex items-center gap-2">
          <span className="font-mono text-xs font-semibold tabular-nums text-foreground">
            {state.countdown}
          </span>
          <span className="font-mono text-[10px] text-muted-foreground">
            → {state.nextTransition}
          </span>
        </div>
      </div>
      {state.phase !== "closed" && (
        <Progress value={state.progress} className="h-1" />
      )}
    </div>
  );
}
