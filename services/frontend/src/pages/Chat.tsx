import { useRef, useEffect } from "react";
import {
  MessageSquare,
  Trash2,
  Bot,
  User,
  Loader2,
  ShieldCheck,
  AlertTriangle,
  Eye,
  BarChart3,
  Settings2,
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
import { PageHeader } from "@/components/feedback/PageHeader";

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
    { label: "System Health", prompt: "Show me the current system health and service status" },
    { label: "Kill Switch Status", prompt: "What is the current kill switch and halt status?" },
    { label: "Broker Connectivity", prompt: "Check broker connectivity and token status" },
    { label: "Model Drift Report", prompt: "Show me the latest ML model drift report" },
  ];

  const ACTION_CATEGORIES = [
    {
      label: "Monitor",
      icon: Eye,
      description: "Portfolio status, risk exposure, strategy health",
    },
    {
      label: "Analyze",
      icon: BarChart3,
      description: "Performance attribution, regime analysis, P&L",
    },
    {
      label: "Control",
      icon: Settings2,
      description: "Strategy toggles, risk limits, kill switch",
    },
  ];

  return (
    <div className="flex flex-col h-full" data-testid="page-chat">
      {/* Header */}
      <div className="px-6 pt-4 pb-0">
        <PageHeader
          icon={<MessageSquare className="w-4.5 h-4.5 text-[var(--color-primary)]" />}
          title="AI Command Center"
          subtitle="All platform mutations routed through conversational AI"
          badge={{
            label: "T0-T3 Tiered Auth",
            icon: <ShieldCheck className="w-3 h-3" />,
            variant: "outline",
          }}
        >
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
        </PageHeader>
      </div>

      {/* Messages area */}
      <div
        ref={scrollRef}
        className="flex-1 min-h-0 overflow-y-auto px-6 py-4 space-y-4"
        data-testid="chat-page-messages"
      >
        {messages.length === 0 && !isLoading ? (
          /* Empty state: Welcome + action categories + quick prompts */
          <div className="flex flex-col items-center justify-center h-full max-w-2xl mx-auto text-center">
            <div className="flex items-center justify-center w-16 h-16 rounded-2xl bg-[var(--color-primary-muted)] mb-4">
              <Bot className="w-8 h-8 text-[var(--color-primary)]" />
            </div>
            <h2 className="text-lg font-semibold text-[var(--color-text-primary)] mb-1">
              Operational Command Interface
            </h2>
            <p className="text-sm text-[var(--color-text-secondary)] mb-6 max-w-sm">
              Your conversational interface to the autonomous trading system.
              Ask questions, monitor strategies, or issue commands.
            </p>

            {/* Action Category cards */}
            <div className="grid grid-cols-3 gap-3 mb-6 w-full">
              {ACTION_CATEGORIES.map((cat) => {
                const Icon = cat.icon;
                return (
                  <Card
                    key={cat.label}
                    className="flex flex-col items-center gap-2 px-4 py-4 bg-[var(--color-surface-1)] border border-[var(--color-surface-3)] hover:border-[var(--color-primary)]/40 hover:bg-[var(--color-primary-muted)]/30 transition-all cursor-default"
                  >
                    <div className="flex items-center justify-center w-9 h-9 rounded-lg bg-[var(--color-surface-3)]">
                      <Icon className="w-4.5 h-4.5 text-[var(--color-primary)]" />
                    </div>
                    <p className="text-xs font-semibold text-[var(--color-text-primary)]">
                      {cat.label}
                    </p>
                    <p className="text-[10px] text-[var(--color-text-muted)] leading-relaxed">
                      {cat.description}
                    </p>
                  </Card>
                );
              })}
            </div>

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
                  className="px-3 py-1.5 text-xs rounded-full border border-[var(--color-surface-3)] text-[var(--color-text-secondary)] hover:text-[var(--color-text-primary)] hover:border-[var(--color-primary)] hover:bg-[var(--color-primary-muted)] transition-all cursor-pointer"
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

      {/* Powered-by footer */}
      <div className="px-6 pt-1 pb-0 text-center">
        <p className="text-[10px] text-[var(--color-text-muted)] font-mono">
          Powered by Chetak AI&nbsp;&middot;&nbsp;T0 Read-Only&nbsp;|&nbsp;T1 Low-Risk&nbsp;|&nbsp;T2 Medium&nbsp;|&nbsp;T3 Critical
        </p>
      </div>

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
