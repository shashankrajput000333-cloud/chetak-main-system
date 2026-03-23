import { MessageSquare, X } from "lucide-react";
import { Button } from "@/components/ui/button";
import { useUIStore } from "@/stores/ui.store";

/**
 * AI Chat Panel — placeholder container.
 * Full AI Chat with SSE streaming will be wired in WP-8.
 */
export function ChatPanel() {
  const chatPanelOpen = useUIStore((s) => s.chatPanelOpen);
  const setChatPanelOpen = useUIStore((s) => s.setChatPanelOpen);

  if (!chatPanelOpen) return null;

  return (
    <aside
      data-testid="chat-panel"
      className="flex flex-col w-[20%] min-w-[280px] max-w-[400px] h-full bg-[var(--color-surface-1)] border-l border-[var(--color-border)]"
    >
      {/* Header */}
      <div className="flex items-center justify-between h-[var(--topbar-h)] px-3 border-b border-[var(--color-border)]">
        <div className="flex items-center gap-2 text-sm font-medium text-[var(--color-text-primary)]">
          <MessageSquare className="w-4 h-4 text-[var(--color-primary)]" />
          AI Chat
        </div>
        <Button
          variant="ghost"
          size="icon-xs"
          onClick={() => setChatPanelOpen(false)}
        >
          <X className="w-3.5 h-3.5" />
        </Button>
      </div>

      {/* Chat body placeholder */}
      <div className="flex-1 flex items-center justify-center p-4">
        <p className="text-xs text-[var(--color-text-muted)] text-center">
          AI Chat will be connected here.
          <br />
          All commands go through conversation.
        </p>
      </div>

      {/* Input placeholder */}
      <div className="p-3 border-t border-[var(--color-border)]">
        <div className="flex items-center gap-2 px-3 py-2 rounded-md bg-[var(--color-surface-2)] text-xs text-[var(--color-text-muted)]">
          Type a command...
        </div>
      </div>
    </aside>
  );
}
