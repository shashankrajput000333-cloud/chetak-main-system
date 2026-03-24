import { useRef, useEffect } from "react";
import {
  MessageSquare,
  Trash2,
  Bot,
  User,
  Loader2,
  ShieldCheck,
  AlertTriangle,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { cn } from "@/lib/utils";
import { useChatStore } from "@/stores/chat.store";
import { useChatStream } from "@/hooks/useChatStream";
import { ChatInput } from "@/components/chat/ChatInput";
import { ToolCallDisplay } from "@/components/chat/ToolCallDisplay";
import { PINDialog } from "@/components/chat/PINDialog";

/**
 * AI Chat — Full-screen institutional command interface.
 *
 * All platform commands are routed through conversational AI.
 * T0 tools execute immediately, T1-T3 require confirmation (with PIN for T2/T3).
 *
 * This is the full-screen variant of the sidebar ChatPanel, designed
 * for deeper conversations and multi-step command workflows.
 */
export default function Chat() {
  const clearMessages = useChatStore((s) => s.clearMessages);
  const scrollRef = useRef<HTMLDivElement>(null);

  const {
    messages,
    isLoading,
    pendingConfirmation,
    error,
    sendMessage,
    confirmAction,
    rejectAction,
  } = useChatStream();

  // Auto-scroll on new messages
  useEffect(() => {
    if (scrollRef.current) {
      scrollRef.current.scrollTop = scrollRef.current.scrollHeight;
    }
  }, [messages, isLoading]);

  const QUICK_PROMPTS = [
    { label: "Portfolio Status", prompt: "Show me today's portfolio summary" },
    { label: "Risk Overview", prompt: "What's the current risk exposure?" },
    { label: "Active Strategies", prompt: "List all active strategies with P&L" },
    { label: "Market Regime", prompt: "What's the current market regime and Hurst exponent?" },
  ];

  return (
    <div className="flex flex-col h-full" data-testid="page-chat">
      {/* Header */}
      <div className="flex items-center justify-between px-6 py-3 border-b border-[var(--color-border)]">
        <div className="flex items-center gap-3">
          <div className="flex items-center justify-center w-8 h-8 rounded-lg bg-[var(--color-primary-muted)]">
            <MessageSquare className="w-4 h-4 text-[var(--color-primary)]" />
          </div>
          <div>
            <h1 className="text-base font-semibold text-[var(--color-text-primary)]">
              AI Command Center
            </h1>
            <p className="text-[11px] text-[var(--color-text-muted)]">
              All platform mutations routed through conversational AI
            </p>
          </div>
        </div>
        <div className="flex items-center gap-2">
          <Badge variant="outline" className="text-[10px] gap-1">
            <ShieldCheck className="w-3 h-3" />
            T0-T3 Tiered Auth
          </Badge>
          {messages.length > 0 && (
            <Button
              variant="ghost"
              size="sm"
              onClick={clearMessages}
              className="text-xs gap-1.5"
              data-testid="chat-page-clear"
            >
              <Trash2 className="w-3.5 h-3.5" />
              Clear
            </Button>
          )}
        </div>
      </div>

      {/* Messages area */}
      <div
        ref={scrollRef}
        className="flex-1 overflow-y-auto px-6 py-4 space-y-4"
        data-testid="chat-page-messages"
      >
        {messages.length === 0 && !isLoading ? (
          /* Empty state: Welcome + quick prompts */
          <div className="flex flex-col items-center justify-center h-full max-w-lg mx-auto text-center">
            <div className="flex items-center justify-center w-16 h-16 rounded-2xl bg-[var(--color-primary-muted)] mb-4">
              <Bot className="w-8 h-8 text-[var(--color-primary)]" />
            </div>
            <h2 className="text-lg font-semibold text-[var(--color-text-primary)] mb-1">
              Chetak AI Assistant
            </h2>
            <p className="text-sm text-[var(--color-text-secondary)] mb-6 max-w-sm">
              Your conversational interface to the autonomous trading system.
              Ask questions, monitor strategies, or issue commands.
            </p>

            {/* Tier explanation */}
            <div className="grid grid-cols-2 gap-2 mb-6 w-full max-w-md">
              {[
                { tier: "T0", label: "Read-Only", desc: "Queries, status checks", color: "var(--color-profit)" },
                { tier: "T1", label: "Low Risk", desc: "Parameter tweaks", color: "var(--color-info)" },
                { tier: "T2", label: "Medium Risk", desc: "Strategy toggles", color: "var(--color-warn)" },
                { tier: "T3", label: "Critical", desc: "Kill switch, capital", color: "var(--color-loss)" },
              ].map((t) => (
                <div
                  key={t.tier}
                  className="flex items-start gap-2 px-3 py-2 rounded-lg bg-[var(--color-surface-1)] border border-[var(--color-surface-3)]"
                >
                  <Badge
                    className="text-[9px] font-mono px-1.5 shrink-0 mt-0.5"
                    style={{ backgroundColor: t.color, color: "#fff" }}
                  >
                    {t.tier}
                  </Badge>
                  <div className="text-left">
                    <p className="text-xs font-medium text-[var(--color-text-primary)]">{t.label}</p>
                    <p className="text-[10px] text-[var(--color-text-muted)]">{t.desc}</p>
                  </div>
                </div>
              ))}
            </div>

            {/* Quick prompts */}
            <div className="flex flex-wrap justify-center gap-2">
              {QUICK_PROMPTS.map((qp) => (
                <button
                  key={qp.label}
                  onClick={() => sendMessage(qp.prompt)}
                  className="px-3 py-1.5 text-xs rounded-full border border-[var(--color-surface-3)] text-[var(--color-text-secondary)] hover:text-[var(--color-text-primary)] hover:border-[var(--color-primary)] hover:bg-[var(--color-primary-muted)] transition-all"
                  data-testid={`quick-prompt-${qp.label.toLowerCase().replace(/\s/g, "-")}`}
                >
                  {qp.label}
                </button>
              ))}
            </div>
          </div>
        ) : (
          /* Rendered messages */
          messages.map((msg, idx) => {
            const isUser = msg.role === "user";
            const isSystem = msg.role === "system";

            return (
              <div
                key={msg.id}
                className={cn(
                  "flex gap-3 max-w-3xl",
                  isUser ? "ml-auto flex-row-reverse" : "",
                )}
                data-testid={`chat-msg-${idx}`}
              >
                {/* Avatar */}
                <div
                  className={cn(
                    "flex items-center justify-center w-7 h-7 rounded-lg shrink-0",
                    isUser
                      ? "bg-[var(--color-surface-3)]"
                      : isSystem
                        ? "bg-[var(--color-warn-bg)]"
                        : "bg-[var(--color-primary-muted)]",
                  )}
                >
                  {isUser ? (
                    <User className="w-3.5 h-3.5 text-[var(--color-text-secondary)]" />
                  ) : isSystem ? (
                    <AlertTriangle className="w-3.5 h-3.5 text-[var(--color-warn)]" />
                  ) : (
                    <Bot className="w-3.5 h-3.5 text-[var(--color-primary)]" />
                  )}
                </div>

                {/* Message body */}
                <Card
                  className={cn(
                    "px-4 py-3 text-sm leading-relaxed",
                    isUser
                      ? "bg-[var(--color-primary-muted)] border-[var(--color-primary)]/20 text-[var(--color-text-primary)]"
                      : "bg-[var(--color-surface-1)] border-[var(--color-surface-3)] text-[var(--color-text-primary)]",
                  )}
                >
                  {msg.parts.map((part, pIdx) => {
                    if (part.type === "text") {
                      return <span key={pIdx}>{part.text}</span>;
                    }
                    if (part.type === "tool_call" || part.type === "tool_result") {
                      return <ToolCallDisplay key={pIdx} part={part} />;
                    }
                    return null;
                  })}
                </Card>
              </div>
            );
          })
        )}

        {/* Loading indicator */}
        {isLoading && (
          <div className="flex items-center gap-3 max-w-3xl" data-testid="chat-loading">
            <div className="flex items-center justify-center w-7 h-7 rounded-lg bg-[var(--color-primary-muted)] shrink-0">
              <Bot className="w-3.5 h-3.5 text-[var(--color-primary)]" />
            </div>
            <Card className="px-4 py-3 bg-[var(--color-surface-1)] border-[var(--color-surface-3)]">
              <div className="flex items-center gap-2 text-sm text-[var(--color-text-muted)]">
                <Loader2 className="w-3.5 h-3.5 animate-spin" />
                Processing...
              </div>
            </Card>
          </div>
        )}
      </div>

      {/* Error display */}
      {error && (
        <div
          data-testid="chat-page-error"
          className="mx-6 mb-2 px-4 py-2 rounded-lg text-xs text-[var(--color-loss)] bg-[var(--color-loss-bg)] border border-[var(--color-loss)]/20"
        >
          {error}
        </div>
      )}

      {/* Input area */}
      <div className="border-t border-[var(--color-border)] px-6 py-3">
        <ChatInput onSend={sendMessage} disabled={isLoading} />
      </div>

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
    </div>
  );
}
