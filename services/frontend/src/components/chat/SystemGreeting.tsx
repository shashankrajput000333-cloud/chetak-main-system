import { useEffect } from "react";
import { useDashboardSummary } from "@/hooks/queries/useDashboard";
import { useChatStore } from "@/stores/chat.store";
import { formatPnL } from "@/lib/formatters";
import { Skeleton } from "@/components/ui/skeleton";

function getGreetingTime(): string {
  const hour = new Date().getHours();
  if (hour < 12) return "Good morning";
  if (hour < 17) return "Good afternoon";
  return "Good evening";
}

export function SystemGreeting() {
  const { data: summary, isLoading } = useDashboardSummary();
  const messages = useChatStore((s) => s.messages);
  const addMessage = useChatStore((s) => s.addMessage);

  // Add greeting as first message only once
  useEffect(() => {
    // Only add greeting when summary loads and no messages exist yet
    if (!summary || messages.length > 0) return;

    const activeCount = summary.active_strategies ?? 0;
    const totalCount = summary.total_strategies ?? 0;
    const netPnl = summary.net_pnl ?? 0;
    const positions = summary.open_positions ?? summary.positions ?? 0;
    const killSwitch = summary.kill_switch_active ?? false;

    const parts: string[] = [getGreetingTime() + "."];

    if (totalCount > 0) {
      parts.push(`${activeCount} strategies active across ${positions} position${positions !== 1 ? "s" : ""}.`);
    }

    if (netPnl !== 0) {
      parts.push(`Today's P&L: ${formatPnL(netPnl)}.`);
    }

    if (killSwitch) {
      parts.push("Kill switch is ACTIVE.");
    } else {
      parts.push("All systems operational.");
    }

    parts.push("How can I help?");

    addMessage({
      id: "system_greeting",
      role: "assistant",
      parts: [{ type: "text", text: parts.join(" ") }],
      timestamp: new Date().toISOString(),
    });
  }, [summary, messages.length, addMessage]);

  if (isLoading && messages.length === 0) {
    return (
      <div className="p-3" data-testid="greeting-loading">
        <Skeleton className="h-16 w-full rounded-lg bg-[var(--color-surface-3)]" />
      </div>
    );
  }

  return null;
}
