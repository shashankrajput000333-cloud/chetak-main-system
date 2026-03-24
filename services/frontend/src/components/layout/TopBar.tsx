import { useState, useEffect } from "react";
import { MessageSquare } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";
import { getMarketSession, REGIME_CONFIG } from "@/lib/constants";
import { useUIStore } from "@/stores/ui.store";
import { useConnectionStore } from "@/stores/connection.store";

export function TopBar() {
  const toggleChatPanel = useUIStore((s) => s.toggleChatPanel);
  const chatPanelOpen = useUIStore((s) => s.chatPanelOpen);
  const wsStatus = useConnectionStore((s) => s.status);
  const [session, setSession] = useState(getMarketSession());

  // Update market session every 10 seconds
  useEffect(() => {
    const timer = setInterval(() => setSession(getMarketSession()), 10_000);
    return () => clearInterval(timer);
  }, []);

  const sessionConfig: Record<string, { label: string; variant: "default" | "secondary" | "destructive" | "outline" }> = {
    "pre-market": { label: "Pre-Market", variant: "outline" },
    open: { label: "Market Open", variant: "default" },
    "post-market": { label: "Post-Market", variant: "secondary" },
    closed: { label: "Market Closed", variant: "secondary" },
  };

  const { label: sessionLabel, variant: sessionVariant } = sessionConfig[session];

  // Placeholder regime — will be wired to /risk/metrics in WP-1
  const regime = "NORMAL";
  const regimeInfo = REGIME_CONFIG[regime] ?? REGIME_CONFIG.NORMAL;

  const isWsConnected = wsStatus === "connected";

  return (
    <header
      data-testid="topbar"
      className="flex items-center justify-between h-[var(--topbar-h)] px-4 bg-[var(--color-surface-1)] border-b border-[var(--color-border)]"
    >
      {/* Left section: Connection + Market + Engine status */}
      <div className="flex items-center gap-3">
        <div className="flex items-center gap-1.5" data-testid="ws-indicator">
          <span
            className={cn(
              "w-2 h-2 rounded-full",
              isWsConnected
                ? "bg-[var(--color-profit)] animate-pulse"
                : "bg-[var(--color-loss)]",
            )}
          />
          <span className="text-[10px] font-mono text-[var(--color-text-muted)]">
            {isWsConnected ? "LIVE" : "OFFLINE"}
          </span>
        </div>
        <div className="w-px h-4 bg-[var(--color-surface-3)]" />
        <Badge variant={sessionVariant} className="text-xs">
          {sessionLabel}
        </Badge>
        <Badge variant="outline" className="text-xs">
          Engine: --
        </Badge>
      </div>

      {/* Center: Regime badge */}
      <div className="flex items-center gap-3">
        <Badge
          variant="outline"
          className="text-xs font-mono"
          style={{
            color: regimeInfo.color,
            backgroundColor: regimeInfo.bg,
            borderColor: "transparent",
          }}
        >
          Regime: {regimeInfo.label}
        </Badge>
      </div>

      {/* Right section: Latency, strategies, Sharpe, chat toggle */}
      <div className="flex items-center gap-3">
        <span className="text-xs text-[var(--color-text-muted)] font-mono">
          Latency: --ms
        </span>
        <span className="text-xs text-[var(--color-text-secondary)]">
          -- Active
        </span>
        <span className="text-xs text-[var(--color-text-secondary)] font-mono">
          Sharpe: --
        </span>
        <Button
          variant="ghost"
          size="icon-xs"
          onClick={toggleChatPanel}
          className={cn(
            chatPanelOpen && "text-[var(--color-primary)] bg-[var(--color-primary-muted)]"
          )}
          data-testid="chat-toggle"
        >
          <MessageSquare className="w-4 h-4" />
        </Button>
      </div>
    </header>
  );
}
