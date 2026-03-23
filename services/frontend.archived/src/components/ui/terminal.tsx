/**
 * Terminal — monospace scrolling display for logs.
 * Shows a terminal-style window with auto-scroll.
 */
import { useRef, useEffect } from "react";
import { cn } from "@/lib/utils";

interface TerminalProps {
  lines: string[];
  className?: string;
  /** Max visible height (default 240px) */
  maxHeight?: number;
  /** Terminal title (default "Training Log") */
  title?: string;
}

export function Terminal({
  lines,
  className,
  maxHeight = 240,
  title = "Training Log",
}: TerminalProps) {
  const scrollRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (scrollRef.current) {
      scrollRef.current.scrollTop = scrollRef.current.scrollHeight;
    }
  }, [lines]);

  return (
    <div
      className={cn(
        "rounded-lg border border-border bg-[#0d1117] overflow-hidden",
        className,
      )}
    >
      {/* Title bar */}
      <div className="flex items-center gap-2 px-3 py-2 bg-surface-100 border-b border-border/50">
        <div className="flex gap-1.5">
          <div className="h-2.5 w-2.5 rounded-full bg-destructive/60" />
          <div className="h-2.5 w-2.5 rounded-full bg-amber-500/60" />
          <div className="h-2.5 w-2.5 rounded-full bg-profit/60" />
        </div>
        <span className="text-[10px] text-muted-foreground font-mono">
          {title}
        </span>
      </div>
      {/* Scrollable content */}
      <div
        ref={scrollRef}
        className="overflow-y-auto p-3 font-mono text-xs leading-relaxed text-emerald-400/90"
        style={{ maxHeight }}
      >
        {lines.length === 0 ? (
          <span className="text-muted-foreground">Waiting for output...</span>
        ) : (
          lines.map((line, i) => (
            <div key={i} className="whitespace-pre-wrap">
              <span className="text-muted-foreground/50 mr-2 select-none">
                {String(i + 1).padStart(3, " ")}
              </span>
              {line}
            </div>
          ))
        )}
      </div>
    </div>
  );
}
