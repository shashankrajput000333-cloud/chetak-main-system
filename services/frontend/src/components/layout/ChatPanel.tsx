import { MessageSquare, X, Trash2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { useUIStore } from "@/stores/ui.store";
import { useChatStore } from "@/stores/chat.store";
import { useChatStream } from "@/hooks/useChatStream";
import { ChatMessages } from "@/components/chat/ChatMessages";
import { ChatInput } from "@/components/chat/ChatInput";
import { SystemGreeting } from "@/components/chat/SystemGreeting";
import { PINDialog } from "@/components/chat/PINDialog";

/**
 * AI Chat Panel — collapsible right panel.
 *
 * All user commands go through conversational AI.
 * T0 tools execute immediately, T1-T3 require confirmation (with PIN for T2/T3).
 */
export function ChatPanel() {
  const chatPanelOpen = useUIStore((s) => s.chatPanelOpen);
  const setChatPanelOpen = useUIStore((s) => s.setChatPanelOpen);
  const clearMessages = useChatStore((s) => s.clearMessages);

  const {
    messages,
    isLoading,
    pendingConfirmation,
    error,
    sendMessage,
    confirmAction,
    rejectAction,
  } = useChatStream();

  if (!chatPanelOpen) return null;

  return (
    <>
      <aside
        data-testid="chat-panel"
        className="flex flex-col w-[320px] min-w-[280px] max-w-[400px] h-full bg-[var(--color-surface-1)] border-l border-[var(--color-border)]"
      >
        {/* Header */}
        <div className="flex items-center justify-between h-[var(--topbar-h)] px-3 border-b border-[var(--color-border)]">
          <div className="flex items-center gap-2 text-sm font-medium text-[var(--color-text-primary)]">
            <MessageSquare className="w-4 h-4 text-[var(--color-primary)]" />
            AI Assistant
          </div>
          <div className="flex items-center gap-1">
            {messages.length > 0 && (
              <Button
                variant="ghost"
                size="icon-xs"
                onClick={clearMessages}
                data-testid="chat-clear-btn"
                title="Clear conversation"
              >
                <Trash2 className="w-3.5 h-3.5" />
              </Button>
            )}
            <Button
              variant="ghost"
              size="icon-xs"
              onClick={() => setChatPanelOpen(false)}
              data-testid="chat-close-btn"
            >
              <X className="w-3.5 h-3.5" />
            </Button>
          </div>
        </div>

        {/* System greeting loader */}
        <SystemGreeting />

        {/* Messages */}
        <ChatMessages
          messages={messages}
          isLoading={isLoading}
          onConfirm={() => {
            if (pendingConfirmation) {
              // T1 actions confirm directly, T2/T3 open PIN dialog
              if (pendingConfirmation.tier === "T1") {
                confirmAction();
              }
              // T2/T3: PINDialog handles it below
            }
          }}
          onReject={rejectAction}
        />

        {/* Error display */}
        {error && (
          <div
            data-testid="chat-error"
            className="mx-3 mb-1 px-3 py-1.5 rounded text-xs text-[var(--color-loss)] bg-[var(--color-loss-bg)]"
          >
            {error}
          </div>
        )}

        {/* Input */}
        <ChatInput onSend={sendMessage} disabled={isLoading} />
      </aside>

      {/* PIN Dialog for T2/T3 confirmations */}
      <PINDialog
        confirmation={
          pendingConfirmation?.tier === "T2" || pendingConfirmation?.tier === "T3"
            ? pendingConfirmation
            : null
        }
        onConfirm={confirmAction}
        onReject={rejectAction}
        error={error}
      />
    </>
  );
}
