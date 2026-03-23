import { useEffect, useRef } from "react";
import { ScrollArea } from "@/components/ui/scroll-area";
import { cn } from "@/lib/utils";
import { formatISTTime } from "@/lib/formatters";
import { ToolCallDisplay } from "./ToolCallDisplay";
import type { ChatMessage, MessagePart } from "@/stores/chat.store";

interface ChatMessagesProps {
  messages: ChatMessage[];
  isLoading: boolean;
  onConfirm?: () => void;
  onReject?: () => void;
}

function renderTextContent(text: string): React.ReactNode {
  // Simple markdown-like rendering: **bold**, *italic*, `code`, newlines
  const parts = text.split(/(\*\*[^*]+\*\*|\*[^*]+\*|`[^`]+`)/g);
  return parts.map((part, i) => {
    if (part.startsWith("**") && part.endsWith("**")) {
      return (
        <strong key={i} className="font-semibold text-[var(--color-text-primary)]">
          {part.slice(2, -2)}
        </strong>
      );
    }
    if (part.startsWith("*") && part.endsWith("*")) {
      return (
        <em key={i} className="italic">
          {part.slice(1, -1)}
        </em>
      );
    }
    if (part.startsWith("`") && part.endsWith("`")) {
      return (
        <code
          key={i}
          className="px-1 py-0.5 rounded text-xs font-mono bg-[var(--color-surface-3)] text-[var(--color-primary)]"
        >
          {part.slice(1, -1)}
        </code>
      );
    }
    // Handle newlines
    return part.split("\n").map((line, j) => (
      <span key={`${i}-${j}`}>
        {j > 0 && <br />}
        {line}
      </span>
    ));
  });
}

function MessagePartRenderer({
  part,
  onConfirm,
  onReject,
}: {
  part: MessagePart;
  onConfirm?: () => void;
  onReject?: () => void;
}) {
  if (part.type === "text") {
    return (
      <div className="text-xs leading-relaxed whitespace-pre-wrap">
        {renderTextContent(part.text)}
      </div>
    );
  }

  if (part.type === "tool_call" || part.type === "tool_result") {
    return (
      <ToolCallDisplay
        part={part}
        onConfirm={onConfirm}
        onReject={onReject}
      />
    );
  }

  return null;
}

function MessageBubble({
  message,
  onConfirm,
  onReject,
}: {
  message: ChatMessage;
  onConfirm?: () => void;
  onReject?: () => void;
}) {
  const isUser = message.role === "user";
  const isSystem = message.role === "system";
  const isError = message.parts.some(
    (p) => p.type === "tool_result" && p.status === "error",
  );

  return (
    <div
      data-testid={`chat-message-${message.role}`}
      className={cn(
        "flex flex-col gap-1 max-w-[90%] animate-fade-in",
        isUser ? "self-end items-end" : "self-start items-start",
      )}
    >
      <div
        className={cn(
          "rounded-lg px-3 py-2",
          isUser &&
            "bg-[var(--color-primary)] text-white",
          !isUser &&
            !isError &&
            "bg-[var(--color-surface-2)] text-[var(--color-text-primary)]",
          isError &&
            "bg-[var(--color-surface-2)] text-[var(--color-text-primary)] border border-[var(--color-loss)]",
          isSystem &&
            "bg-[var(--color-surface-2)] text-[var(--color-text-secondary)]",
        )}
      >
        {message.parts.map((part, i) => (
          <MessagePartRenderer
            key={i}
            part={part}
            onConfirm={onConfirm}
            onReject={onReject}
          />
        ))}
      </div>
      <span className="text-[10px] font-mono text-[var(--color-text-muted)] px-1">
        {formatISTTime(message.timestamp)}
      </span>
    </div>
  );
}

export function ChatMessages({
  messages,
  isLoading,
  onConfirm,
  onReject,
}: ChatMessagesProps) {
  const scrollRef = useRef<HTMLDivElement>(null);

  // Auto-scroll to bottom on new messages
  useEffect(() => {
    if (scrollRef.current) {
      const viewport = scrollRef.current.querySelector(
        "[data-slot='scroll-area-viewport']",
      );
      if (viewport) {
        viewport.scrollTop = viewport.scrollHeight;
      }
    }
  }, [messages.length]);

  return (
    <ScrollArea
      ref={scrollRef}
      className="flex-1"
      data-testid="chat-messages"
    >
      <div className="flex flex-col gap-3 p-3">
        {messages.map((msg) => (
          <MessageBubble
            key={msg.id}
            message={msg}
            onConfirm={onConfirm}
            onReject={onReject}
          />
        ))}

        {isLoading && (
          <div
            data-testid="chat-loading"
            className="self-start flex items-center gap-2 px-3 py-2 rounded-lg bg-[var(--color-surface-2)] animate-pulse-glow"
          >
            <div className="flex gap-1">
              <span className="w-1.5 h-1.5 rounded-full bg-[var(--color-text-muted)] animate-bounce" style={{ animationDelay: "0ms" }} />
              <span className="w-1.5 h-1.5 rounded-full bg-[var(--color-text-muted)] animate-bounce" style={{ animationDelay: "150ms" }} />
              <span className="w-1.5 h-1.5 rounded-full bg-[var(--color-text-muted)] animate-bounce" style={{ animationDelay: "300ms" }} />
            </div>
            <span className="text-xs text-[var(--color-text-muted)]">
              AI is thinking...
            </span>
          </div>
        )}
      </div>
    </ScrollArea>
  );
}
