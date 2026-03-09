import { useState, useRef, useEffect, useCallback } from "react";
import { useMutation } from "@tanstack/react-query";
import { toast } from "sonner";
import {
  Send,
  Bot,
  User,
  Wrench,
  ShieldCheck,
  ShieldX,
  Lock,
  CheckCircle,
  XCircle,
  MessageSquare,
} from "lucide-react";
import { chatApi } from "@/api/endpoints/chat";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Badge } from "@/components/ui/badge";
import { EmptyState } from "@/components/feedback/empty-state";
import { formatISTTime } from "@/lib/formatters";
import type {
  ChatMessage,
  ChatResponse,
  ToolCall,
  PendingTool,
} from "@/types/chat";

function ToolCallCard({ tool }: { tool: ToolCall }) {
  const statusIcon = {
    completed: <CheckCircle className="h-3.5 w-3.5 text-[var(--color-profit)]" />,
    failed: <XCircle className="h-3.5 w-3.5 text-[var(--color-loss)]" />,
  };

  const statusVariant = {
    completed: "default" as const,
    failed: "destructive" as const,
  };

  return (
    <div className="mt-2 rounded-lg border border-[var(--color-surface-3)] bg-[var(--color-surface-1)] p-3">
      <div className="flex items-center gap-2 mb-2">
        <Wrench className="h-3.5 w-3.5 text-[var(--color-text-muted)]" />
        <span className="text-xs font-mono font-medium text-[var(--color-text-primary)]">
          {tool.tool_name}
        </span>
        <Badge variant={statusVariant[tool.status]} className="text-[10px] ml-auto">
          <span className="flex items-center gap-1">
            {statusIcon[tool.status]}
            {tool.status}
          </span>
        </Badge>
      </div>
      {Object.keys(tool.args).length > 0 && (
        <pre className="text-[11px] text-[var(--color-text-secondary)] bg-[var(--color-surface-2)] rounded p-2 overflow-x-auto mb-1">
          {JSON.stringify(tool.args, null, 2)}
        </pre>
      )}
      {tool.result && (
        <div className="text-xs text-[var(--color-text-secondary)] mt-1 border-t border-[var(--color-surface-3)] pt-1">
          {tool.result}
        </div>
      )}
    </div>
  );
}

function PendingToolCard({
  tool,
  conversationId,
  onResolved,
}: {
  tool: PendingTool;
  conversationId: string;
  onResolved: () => void;
}) {
  const [pin, setPin] = useState("");

  const confirmMutation = useMutation({
    mutationFn: () =>
      chatApi.confirmTool(conversationId, tool.requires_pin ? pin : undefined),
    onSuccess: () => {
      toast.success(`Tool "${tool.tool_name}" approved`);
      onResolved();
    },
    onError: () => {
      toast.error("Failed to approve tool");
    },
  });

  const rejectMutation = useMutation({
    mutationFn: () => chatApi.rejectTool(conversationId),
    onSuccess: () => {
      toast.info(`Tool "${tool.tool_name}" rejected`);
      onResolved();
    },
    onError: () => {
      toast.error("Failed to reject tool");
    },
  });

  return (
    <div className="mt-3 rounded-lg border-2 border-[var(--color-warn)] bg-[var(--color-surface-1)] p-4">
      <div className="flex items-center gap-2 mb-3">
        <ShieldCheck className="h-4 w-4 text-[var(--color-warn)]" />
        <span className="text-sm font-medium text-[var(--color-text-primary)]">
          Tool Approval Required
        </span>
        <Badge variant="outline" className="text-[10px] uppercase ml-auto">
          {tool.tier}
        </Badge>
      </div>

      <div className="mb-3">
        <span className="text-xs font-mono text-[var(--color-text-secondary)]">
          {tool.tool_name}
        </span>
        <p className="text-xs text-[var(--color-text-muted)] mt-1">
          {tool.description}
        </p>
      </div>

      {Object.keys(tool.args).length > 0 && (
        <pre className="text-[11px] text-[var(--color-text-secondary)] bg-[var(--color-surface-2)] rounded p-2 overflow-x-auto mb-3">
          {JSON.stringify(tool.args, null, 2)}
        </pre>
      )}

      {tool.requires_pin && (
        <div className="flex items-center gap-2 mb-3">
          <Lock className="h-3.5 w-3.5 text-[var(--color-text-muted)]" />
          <Input
            type="password"
            placeholder="Enter PIN to confirm"
            value={pin}
            onChange={(e) => setPin(e.target.value)}
            className="h-8 text-sm max-w-[200px]"
          />
        </div>
      )}

      <div className="flex items-center gap-2">
        <Button
          size="sm"
          onClick={() => confirmMutation.mutate()}
          disabled={
            confirmMutation.isPending ||
            rejectMutation.isPending ||
            (tool.requires_pin && !pin)
          }
        >
          <ShieldCheck className="h-3.5 w-3.5 mr-1" />
          Approve
        </Button>
        <Button
          size="sm"
          variant="outline"
          onClick={() => rejectMutation.mutate()}
          disabled={confirmMutation.isPending || rejectMutation.isPending}
        >
          <ShieldX className="h-3.5 w-3.5 mr-1" />
          Reject
        </Button>
      </div>
    </div>
  );
}

function MessageBubble({
  message,
  conversationId,
  onToolResolved,
}: {
  message: ChatMessage;
  conversationId: string;
  onToolResolved: () => void;
}) {
  const isUser = message.role === "user";
  const isSystem = message.role === "system";

  return (
    <div
      className={`flex ${isUser ? "justify-end" : "justify-start"} mb-3`}
    >
      <div
        className={`max-w-[80%] ${
          isUser
            ? "bg-[var(--color-primary)] text-white rounded-2xl rounded-br-md"
            : isSystem
              ? "bg-[var(--color-surface-3)] text-[var(--color-text-secondary)] rounded-2xl text-center italic"
              : "bg-[var(--color-surface-2)] text-[var(--color-text-primary)] rounded-2xl rounded-bl-md"
        } px-4 py-2.5`}
      >
        {/* Role icon */}
        <div className="flex items-center gap-1.5 mb-1">
          {isUser ? (
            <User className="h-3 w-3 opacity-70" />
          ) : (
            <Bot className="h-3 w-3 opacity-70" />
          )}
          <span className="text-[10px] opacity-60">
            {isUser ? "You" : message.role === "system" ? "System" : "Assistant"}
            {" \u00b7 "}
            {formatISTTime(message.timestamp)}
          </span>
        </div>

        {/* Message content */}
        <div className="text-sm whitespace-pre-wrap break-words">
          {message.content}
        </div>

        {/* Tool calls */}
        {message.tool_calls?.map((tool, idx) => (
          <ToolCallCard key={`${tool.tool_name}-${idx}`} tool={tool} />
        ))}

        {/* Pending tool approval */}
        {message.pending_tool && (
          <PendingToolCard
            tool={message.pending_tool}
            conversationId={conversationId}
            onResolved={onToolResolved}
          />
        )}
      </div>
    </div>
  );
}

export default function ChatPage() {
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [conversationId, setConversationId] = useState<string>("");
  const [inputValue, setInputValue] = useState("");
  const scrollRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLInputElement>(null);

  // Auto-scroll to bottom when messages change
  useEffect(() => {
    if (scrollRef.current) {
      scrollRef.current.scrollTop = scrollRef.current.scrollHeight;
    }
  }, [messages]);

  const sendMutation = useMutation({
    mutationFn: (message: string) =>
      chatApi.sendMessage({
        message,
        conversation_id: conversationId || undefined,
      }),
    onSuccess: (response) => {
      const data: ChatResponse = response.data;
      setConversationId(data.conversation_id);
      setMessages((prev) => [...prev, data.message]);
    },
    onError: () => {
      toast.error("Failed to send message");
    },
  });

  const handleSend = useCallback(() => {
    const trimmed = inputValue.trim();
    if (!trimmed || sendMutation.isPending) return;

    // Add user message optimistically
    const userMessage: ChatMessage = {
      id: `user-${Date.now()}`,
      role: "user",
      content: trimmed,
      timestamp: new Date().toISOString(),
    };
    setMessages((prev) => [...prev, userMessage]);
    setInputValue("");
    sendMutation.mutate(trimmed);
  }, [inputValue, sendMutation]);

  const handleKeyDown = useCallback(
    (e: React.KeyboardEvent) => {
      if (e.key === "Enter" && !e.shiftKey) {
        e.preventDefault();
        handleSend();
      }
    },
    [handleSend],
  );

  function handleToolResolved() {
    // Refresh conversation to get updated tool states
    if (conversationId) {
      chatApi.getHistory(conversationId).then((response) => {
        setMessages(response.data);
      });
    }
  }

  return (
    <div className="flex flex-col h-full p-4">
      <Card className="flex flex-col flex-1 min-h-0">
        {/* Header */}
        <CardHeader className="py-3 border-b border-[var(--color-surface-3)]">
          <CardTitle className="text-sm font-medium flex items-center gap-2">
            <MessageSquare className="h-4 w-4 text-[var(--color-primary)]" />
            AI Chat
            {conversationId && (
              <Badge variant="secondary" className="text-[10px] ml-auto font-mono">
                {conversationId.slice(0, 8)}
              </Badge>
            )}
          </CardTitle>
        </CardHeader>

        {/* Message area */}
        <CardContent className="flex-1 min-h-0 p-0">
          <div
            ref={scrollRef}
            className="h-full overflow-y-auto p-4"
          >
            {messages.length === 0 ? (
              <div className="flex items-center justify-center h-full">
                <EmptyState
                  icon={<Bot className="h-10 w-10" />}
                  title="Start a conversation"
                  description="Ask about your portfolio, strategies, market analysis, or request trading actions"
                />
              </div>
            ) : (
              messages.map((msg) => (
                <MessageBubble
                  key={msg.id}
                  message={msg}
                  conversationId={conversationId}
                  onToolResolved={handleToolResolved}
                />
              ))
            )}

            {/* Typing indicator */}
            {sendMutation.isPending && (
              <div className="flex justify-start mb-3">
                <div className="bg-[var(--color-surface-2)] rounded-2xl rounded-bl-md px-4 py-3">
                  <div className="flex items-center gap-1.5">
                    <Bot className="h-3 w-3 opacity-70 text-[var(--color-text-muted)]" />
                    <div className="flex gap-1">
                      <span className="w-1.5 h-1.5 bg-[var(--color-text-muted)] rounded-full animate-bounce" style={{ animationDelay: "0ms" }} />
                      <span className="w-1.5 h-1.5 bg-[var(--color-text-muted)] rounded-full animate-bounce" style={{ animationDelay: "150ms" }} />
                      <span className="w-1.5 h-1.5 bg-[var(--color-text-muted)] rounded-full animate-bounce" style={{ animationDelay: "300ms" }} />
                    </div>
                  </div>
                </div>
              </div>
            )}
          </div>
        </CardContent>

        {/* Input bar */}
        <div className="border-t border-[var(--color-surface-3)] p-3">
          <div className="flex items-center gap-2">
            <Input
              ref={inputRef}
              value={inputValue}
              onChange={(e) => setInputValue(e.target.value)}
              onKeyDown={handleKeyDown}
              placeholder="Type a message..."
              className="flex-1 h-9 text-sm"
              disabled={sendMutation.isPending}
            />
            <Button
              size="sm"
              onClick={handleSend}
              disabled={!inputValue.trim() || sendMutation.isPending}
              className="h-9 px-3"
            >
              <Send className="h-4 w-4" />
            </Button>
          </div>
          <p className="text-[10px] text-[var(--color-text-muted)] mt-1.5 ml-1">
            Press Enter to send. Actions requiring approval will prompt for confirmation.
          </p>
        </div>
      </Card>
    </div>
  );
}