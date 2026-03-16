import { useState, useRef, useEffect, useCallback } from "react";
import {
  Send,
  Bot,
  User,
  Loader2,
  ShieldCheck,
  AlertTriangle,
  Package,
  TrendingUp,
  X,
  Lock,
  Settings2,
} from "lucide-react";
import { Card, CardContent } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { ScrollArea } from "@/components/ui/scroll-area";
import { Separator } from "@/components/ui/separator";
import { Input } from "@/components/ui/input";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import PinChallenge from "@/components/forms/PinChallenge";
import {
  Tooltip,
  TooltipContent,
  TooltipTrigger,
} from "@/components/ui/tooltip";
import { cn } from "@/lib/utils";
import { formatINR, formatISTTime } from "@/lib/formatters";
import api from "@/api/client";
import { chatApi } from "@/api/endpoints/chat";
import type {
  ChatMessage,
  MessagePart,
  ToolCallPart,
  ToolResultPart,
} from "@/api/endpoints/chat";

// ── Types ──────────────────────────────────────────────

type AIProvider = "claude" | "gpt4" | "gpt4o-mini";

const PROVIDER_LABELS: Record<AIProvider, string> = {
  claude: "Claude (Recommended)",
  gpt4: "GPT-4o",
  "gpt4o-mini": "GPT-4o Mini",
};

const SUGGESTIONS = [
  "What's my P&L today?",
  "Show open positions",
  "Which strategy is performing best?",
  "What's the ML pipeline status?",
  "Show risk summary",
];

// ── Mock data for demo ─────────────────────────────────

function createId() {
  return `msg_${Date.now()}_${Math.random().toString(36).slice(2, 8)}`;
}

const SYSTEM_MESSAGE: ChatMessage = {
  id: "system_welcome",
  role: "system",
  parts: [
    {
      type: "text",
      text: "Chetak AI Assistant — I can help you monitor positions, analyze strategies, and execute trades. Ask me anything about your portfolio.",
    },
  ],
  timestamp: new Date().toISOString(),
};

// Simulated responses for demo (backend doesn't exist yet)
function simulateResponse(userMessage: string): ChatMessage {
  const lower = userMessage.toLowerCase();

  if (lower.includes("p&l") || lower.includes("pnl")) {
    return {
      id: createId(),
      role: "assistant",
      parts: [
        {
          type: "tool_call",
          tool_name: "get_dashboard_summary",
          tool_id: "tc_1",
          args: {},
          tier: "T0",
        },
        {
          type: "tool_result",
          tool_id: "tc_1",
          result: {
            net_pnl: 45230,
            realized_pnl: 38500,
            unrealized_pnl: 6730,
            positions: 5,
            orders_filled: 12,
            win_rate: 67,
          },
          status: "success",
        },
        {
          type: "text",
          text: "Here's your trading summary for today:\n\n**Net P&L**: +₹45,230\n- Realized: +₹38,500\n- Unrealized: +₹6,730\n\n**Activity**: 5 positions open, 12 orders filled, 67% win rate.\n\nYour best performer is **momentum_rsi** (+₹28,400). Would you like more details on any strategy?",
        },
      ],
      timestamp: new Date().toISOString(),
    };
  }

  if (lower.includes("position")) {
    return {
      id: createId(),
      role: "assistant",
      parts: [
        {
          type: "tool_call",
          tool_name: "get_positions",
          tool_id: "tc_2",
          args: {},
          tier: "T0",
        },
        {
          type: "tool_result",
          tool_id: "tc_2",
          result: {
            positions: [
              { symbol: "RELIANCE", qty: 100, entry: 2840, ltp: 2850, pnl: 1000 },
              { symbol: "TCS", qty: -50, entry: 3430, ltp: 3420, pnl: 500 },
              { symbol: "INFY", qty: 75, entry: 1580, ltp: 1595, pnl: 1125 },
            ],
          },
          status: "success",
        },
        {
          type: "text",
          text: "You have **3 open positions**:\n\n| Symbol | Qty | Entry | LTP | P&L |\n|--------|-----|-------|-----|-----|\n| RELIANCE | 100 | ₹2,840 | ₹2,850 | +₹1,000 |\n| TCS | -50 | ₹3,430 | ₹3,420 | +₹500 |\n| INFY | 75 | ₹1,580 | ₹1,595 | +₹1,125 |\n\nAll positions are in profit. Would you like to close any?",
        },
      ],
      timestamp: new Date().toISOString(),
    };
  }

  if (lower.includes("close") && (lower.includes("tcs") || lower.includes("position"))) {
    return {
      id: createId(),
      role: "assistant",
      parts: [
        {
          type: "text",
          text: "I'll close your TCS position:",
        },
        {
          type: "tool_call",
          tool_name: "close_position",
          tool_id: "tc_3",
          args: { symbol: "TCS", quantity: 50, side: "BUY", type: "MARKET" },
          tier: "T2",
        },
      ],
      timestamp: new Date().toISOString(),
    };
  }

  if (lower.includes("ml") || lower.includes("pipeline")) {
    return {
      id: createId(),
      role: "assistant",
      parts: [
        {
          type: "tool_call",
          tool_name: "get_ml_status",
          tool_id: "tc_4",
          args: {},
          tier: "T0",
        },
        {
          type: "tool_result",
          tool_id: "tc_4",
          result: {
            anomaly_detector: { active: true, warmup: "200/200", threshold: 4.5 },
            drift_monitor: { active: false, reason: "No reference set" },
            model_server: { champion: "xgb_v2.1", accuracy: 62.3 },
          },
          status: "success",
        },
        {
          type: "text",
          text: "**ML Pipeline Status**:\n\n- **Anomaly Detector**: Active, fully warmed up (200/200 samples), threshold 4.5σ\n- **Drift Monitor**: Inactive — no reference set configured. Consider training a reference distribution.\n- **Model Server**: Champion model `xgb_v2.1` running at 62.3% accuracy\n\nThe drift monitor needs a reference dataset to start monitoring for feature distribution shifts.",
        },
      ],
      timestamp: new Date().toISOString(),
    };
  }

  if (lower.includes("risk") || lower.includes("kill")) {
    return {
      id: createId(),
      role: "assistant",
      parts: [
        {
          type: "text",
          text: "**Risk Summary**:\n\n- **Kill Switch**: Inactive (GREEN)\n- **VaR 95%**: ₹2,10,000\n- **Max Drawdown**: -3.2% (well within limits)\n- **Concentration (HHI)**: 0.23 (moderate diversification)\n- **Active Strategies**: 5/8 enabled\n\nNo risk alerts at this time. All metrics within normal parameters.",
        },
      ],
      timestamp: new Date().toISOString(),
    };
  }

  return {
    id: createId(),
    role: "assistant",
    parts: [
      {
        type: "text",
        text: `I can help you with:\n\n- **Portfolio**: P&L, positions, orders, strategy performance\n- **Trading**: Place orders, close positions, manage strategies\n- **Risk**: Kill switch status, VaR, drawdown, concentration\n- **ML**: Pipeline status, drift monitoring, anomaly detection\n- **Analysis**: Strategy comparison, performance attribution\n\nTry asking: *"What's my P&L today?"* or *"Show open positions"*`,
      },
    ],
    timestamp: new Date().toISOString(),
  };
}

// ── Tool Card Components ───────────────────────────────

function ToolCallCard({ part }: { part: ToolCallPart }) {
  const tierColors: Record<string, string> = {
    T0: "bg-blue-500/10 text-blue-400 border-blue-500/20",
    T1: "bg-amber-500/10 text-amber-400 border-amber-500/20",
    T2: "bg-orange-500/10 text-orange-400 border-orange-500/20",
    T3: "bg-red-500/10 text-red-400 border-red-500/20",
  };

  const tierIcons: Record<string, typeof ShieldCheck> = {
    T0: Package,
    T1: Settings2,
    T2: TrendingUp,
    T3: AlertTriangle,
  };

  const TierIcon = tierIcons[part.tier] ?? Package;

  return (
    <div
      className={cn(
        "flex items-center gap-2 rounded-md border px-3 py-2 text-xs",
        tierColors[part.tier] ?? tierColors.T0,
      )}
    >
      <TierIcon className="size-3.5 shrink-0" />
      <span className="font-mono">{part.tool_name}</span>
      <Badge variant="outline" className="ml-auto text-[10px]">
        {part.tier}
      </Badge>
    </div>
  );
}

function ToolResultCard({ part }: { part: ToolResultPart }) {
  if (part.status === "error") {
    return (
      <div className="rounded-md border border-loss/20 bg-loss/5 px-3 py-2 text-xs text-loss">
        Tool error: {JSON.stringify(part.result)}
      </div>
    );
  }

  // Render position results as a table
  const positions = part.result.positions as
    | Array<{ symbol: string; qty: number; entry: number; ltp: number; pnl: number }>
    | undefined;

  if (positions) {
    return (
      <div className="overflow-hidden rounded-md border border-border">
        <table className="w-full text-xs">
          <thead>
            <tr className="border-b border-border bg-muted/30">
              <th className="px-3 py-1.5 text-left font-medium text-muted-foreground">Symbol</th>
              <th className="px-3 py-1.5 text-right font-medium text-muted-foreground">Qty</th>
              <th className="px-3 py-1.5 text-right font-medium text-muted-foreground">Entry</th>
              <th className="px-3 py-1.5 text-right font-medium text-muted-foreground">LTP</th>
              <th className="px-3 py-1.5 text-right font-medium text-muted-foreground">P&L</th>
            </tr>
          </thead>
          <tbody>
            {positions.map((p) => (
              <tr key={p.symbol} className="border-b border-border/50 last:border-0">
                <td className="px-3 py-1.5 font-mono font-medium">{p.symbol}</td>
                <td className={cn("px-3 py-1.5 text-right font-mono", p.qty > 0 ? "text-profit" : "text-loss")}>
                  {p.qty}
                </td>
                <td className="px-3 py-1.5 text-right font-mono text-muted-foreground">{formatINR(p.entry)}</td>
                <td className="px-3 py-1.5 text-right font-mono">{formatINR(p.ltp)}</td>
                <td className={cn("px-3 py-1.5 text-right font-mono font-medium", p.pnl >= 0 ? "text-profit" : "text-loss")}>
                  {p.pnl >= 0 ? "+" : ""}{formatINR(p.pnl)}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    );
  }

  // Render dashboard summary as stat cards
  if (part.result.net_pnl !== undefined) {
    const r = part.result as {
      net_pnl: number;
      realized_pnl: number;
      unrealized_pnl: number;
      positions: number;
      orders_filled: number;
      win_rate: number;
    };
    return (
      <div className="grid grid-cols-3 gap-2">
        <div className="rounded-md border border-border bg-muted/20 p-2 text-center">
          <div className="text-[10px] text-muted-foreground">Net P&L</div>
          <div className={cn("text-sm font-bold font-mono", r.net_pnl >= 0 ? "text-profit" : "text-loss")}>
            {r.net_pnl >= 0 ? "+" : ""}{formatINR(r.net_pnl)}
          </div>
        </div>
        <div className="rounded-md border border-border bg-muted/20 p-2 text-center">
          <div className="text-[10px] text-muted-foreground">Positions</div>
          <div className="text-sm font-bold font-mono">{r.positions}</div>
        </div>
        <div className="rounded-md border border-border bg-muted/20 p-2 text-center">
          <div className="text-[10px] text-muted-foreground">Win Rate</div>
          <div className="text-sm font-bold font-mono">{r.win_rate}%</div>
        </div>
      </div>
    );
  }

  return null;
}

function OrderPreviewCard({
  part,
  onConfirm,
  onReject,
}: {
  part: ToolCallPart;
  onConfirm: () => void;
  onReject: () => void;
}) {
  const args = part.args as {
    symbol?: string;
    quantity?: number;
    side?: string;
    type?: string;
  };

  return (
    <Card className="border-amber-500/30 bg-amber-500/5">
      <CardContent className="pt-4">
        <div className="mb-3 flex items-center gap-2">
          <AlertTriangle className="size-4 text-amber-400" />
          <span className="text-sm font-medium text-amber-400">Order Confirmation Required</span>
          <Badge variant="outline" className="ml-auto text-[10px] border-amber-500/30 text-amber-400">
            PIN Required
          </Badge>
        </div>
        <div className="mb-3 space-y-1 text-sm">
          <div className="flex justify-between">
            <span className="text-muted-foreground">Action</span>
            <span className={cn("font-medium", args.side === "BUY" ? "text-profit" : "text-loss")}>
              {args.side} {args.quantity} {args.symbol}
            </span>
          </div>
          <div className="flex justify-between">
            <span className="text-muted-foreground">Order Type</span>
            <span className="font-mono">{args.type}</span>
          </div>
        </div>
        <div className="flex gap-2">
          <Button size="sm" variant="default" className="flex-1" onClick={onConfirm}>
            <Lock className="mr-1 size-3.5" /> Confirm with PIN
          </Button>
          <Button size="sm" variant="ghost" onClick={onReject}>
            <X className="mr-1 size-3.5" /> Cancel
          </Button>
        </div>
      </CardContent>
    </Card>
  );
}

// ── Message Bubble ─────────────────────────────────────

function MessageBubble({
  message,
  onConfirmTool,
  onRejectTool,
}: {
  message: ChatMessage;
  onConfirmTool: (toolId: string) => void;
  onRejectTool: (toolId: string) => void;
}) {
  const isUser = message.role === "user";
  const isSystem = message.role === "system";

  return (
    <div
      className={cn(
        "flex gap-3",
        isUser && "flex-row-reverse",
      )}
    >
      {/* Avatar */}
      <div
        className={cn(
          "flex size-8 shrink-0 items-center justify-center rounded-full",
          isUser
            ? "bg-primary/20 text-primary"
            : isSystem
              ? "bg-muted text-muted-foreground"
              : "bg-violet-500/20 text-violet-400",
        )}
      >
        {isUser ? <User className="size-4" /> : <Bot className="size-4" />}
      </div>

      {/* Content */}
      <div className={cn("flex max-w-[80%] flex-col gap-2", isUser && "items-end")}>
        <div className="flex items-center gap-2">
          <span className="text-xs font-medium text-muted-foreground">
            {isUser ? "You" : isSystem ? "System" : "Assistant"}
          </span>
          <span className="text-[10px] text-muted-foreground/60">
            {formatISTTime(message.timestamp)}
          </span>
        </div>

        {message.parts.map((part, i) => (
          <MessagePartRenderer
            key={i}
            part={part}
            isUser={isUser}
            onConfirmTool={onConfirmTool}
            onRejectTool={onRejectTool}
          />
        ))}
      </div>
    </div>
  );
}

function MessagePartRenderer({
  part,
  isUser,
  onConfirmTool,
  onRejectTool,
}: {
  part: MessagePart;
  isUser: boolean;
  onConfirmTool: (toolId: string) => void;
  onRejectTool: (toolId: string) => void;
}) {
  if (part.type === "text") {
    return (
      <div
        className={cn(
          "rounded-lg px-4 py-2.5 text-sm leading-relaxed",
          isUser
            ? "bg-primary text-primary-foreground"
            : "bg-muted/50 text-foreground",
        )}
      >
        <FormattedText text={part.text} />
      </div>
    );
  }

  if (part.type === "tool_call") {
    // T2/T3 tools need confirmation
    if (part.tier === "T2" || part.tier === "T3") {
      return (
        <OrderPreviewCard
          part={part}
          onConfirm={() => onConfirmTool(part.tool_id)}
          onReject={() => onRejectTool(part.tool_id)}
        />
      );
    }
    return <ToolCallCard part={part} />;
  }

  if (part.type === "tool_result") {
    return <ToolResultCard part={part} />;
  }

  return null;
}

/** Simple markdown-like text formatting */
function FormattedText({ text }: { text: string }) {
  const lines = text.split("\n");

  return (
    <div className="space-y-1">
      {lines.map((line, i) => {
        if (!line.trim()) return <div key={i} className="h-1" />;

        // Bold
        const formatted = line.replace(
          /\*\*(.+?)\*\*/g,
          '<strong class="font-semibold">$1</strong>',
        );

        // Italic
        const withItalic = formatted.replace(
          /\*(.+?)\*/g,
          '<em class="italic text-muted-foreground">$1</em>',
        );

        // Code
        const withCode = withItalic.replace(
          /`(.+?)`/g,
          '<code class="rounded bg-muted px-1 py-0.5 font-mono text-xs">$1</code>',
        );

        // List items
        if (line.trim().startsWith("- ")) {
          return (
            <div key={i} className="flex gap-2 pl-2">
              <span className="text-muted-foreground">•</span>
              <span dangerouslySetInnerHTML={{ __html: withCode.replace(/^-\s*/, "") }} />
            </div>
          );
        }

        // Table rows (simple pipe-delimited)
        if (line.includes("|") && !line.match(/^\|[-\s|]+\|$/)) {
          const cells = line.split("|").filter(Boolean).map((c) => c.trim());
          if (cells.length > 1) {
            return (
              <div key={i} className="flex gap-4 font-mono text-xs">
                {cells.map((cell, ci) => (
                  <span key={ci} className="min-w-[60px]">
                    {cell}
                  </span>
                ))}
              </div>
            );
          }
        }

        // Separator lines (|---|---|)
        if (line.match(/^\|[-\s|]+\|$/)) return null;

        return <div key={i} dangerouslySetInnerHTML={{ __html: withCode }} />;
      })}
    </div>
  );
}

// ── Main Page ──────────────────────────────────────────

type ConnectionStatus = "connected" | "demo" | "checking";

export default function ChatPage() {
  const [messages, setMessages] = useState<ChatMessage[]>([SYSTEM_MESSAGE]);
  const [input, setInput] = useState("");
  const [isLoading, setIsLoading] = useState(false);
  const [conversationId, setConversationId] = useState<string | undefined>();
  const [connectionStatus, setConnectionStatus] = useState<ConnectionStatus>("checking");
  const [provider, setProvider] = useState<AIProvider>(() => {
    return (localStorage.getItem("chetak-ai-provider") as AIProvider) || "claude";
  });
  const [pinDialogOpen, setPinDialogOpen] = useState(false);
  const [pendingToolId, setPendingToolId] = useState<string | null>(null);
  const scrollRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLInputElement>(null);

  // Auto-scroll to bottom on new messages
  useEffect(() => {
    if (scrollRef.current) {
      const el = scrollRef.current;
      el.scrollTop = el.scrollHeight;
    }
  }, [messages]);

  // Focus input on mount
  useEffect(() => {
    inputRef.current?.focus();
  }, []);

  // Check backend connectivity on mount (HEAD request — no conversation side-effects)
  useEffect(() => {
    let cancelled = false;
    async function check() {
      try {
        await api.head("/chat/message");
        if (!cancelled) setConnectionStatus("connected");
      } catch {
        if (!cancelled) setConnectionStatus("demo");
      }
    }
    check();
    return () => { cancelled = true; };
  }, []);

  // Save provider preference
  useEffect(() => {
    localStorage.setItem("chetak-ai-provider", provider);
  }, [provider]);

  const handleSend = useCallback(async () => {
    const trimmed = input.trim();
    if (!trimmed || isLoading) return;

    const userMsg: ChatMessage = {
      id: createId(),
      role: "user",
      parts: [{ type: "text", text: trimmed }],
      timestamp: new Date().toISOString(),
    };

    setMessages((prev) => [...prev, userMsg]);
    setInput("");
    setIsLoading(true);

    try {
      const { data } = await chatApi.sendMessage({
        message: trimmed,
        conversation_id: conversationId,
        provider,
      });
      setConversationId(data.conversation_id);
      setMessages((prev) => [...prev, data.message]);
      if (connectionStatus !== "connected") setConnectionStatus("connected");
    } catch {
      // Fallback to simulated response if backend unavailable
      if (connectionStatus !== "demo") setConnectionStatus("demo");
      const assistantMsg = simulateResponse(trimmed);
      setMessages((prev) => [...prev, assistantMsg]);
    }

    setIsLoading(false);
    inputRef.current?.focus();
  }, [input, isLoading, conversationId, provider]);

  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      handleSend();
    }
  };

  const handleSuggestion = (text: string) => {
    setInput(text);
    inputRef.current?.focus();
  };

  const handleConfirmTool = useCallback((toolId: string) => {
    if (!conversationId) return;
    setPendingToolId(toolId);
    setPinDialogOpen(true);
  }, [conversationId]);

  const handlePinSubmit = useCallback(async (pin: string) => {
    setPinDialogOpen(false);
    const toolId = pendingToolId;
    setPendingToolId(null);
    if (!conversationId || !toolId) return;

    try {
      await chatApi.confirmTool(conversationId, toolId, pin);
      setMessages((prev) => [
        ...prev,
        {
          id: createId(),
          role: "assistant",
          parts: [
            {
              type: "tool_result",
              tool_id: toolId,
              result: { message: "Action confirmed and executed." },
              status: "success",
            },
          ],
          timestamp: new Date().toISOString(),
        },
      ]);
    } catch {
      setMessages((prev) => [
        ...prev,
        {
          id: createId(),
          role: "assistant",
          parts: [
            {
              type: "tool_result",
              tool_id: toolId,
              result: { message: "Confirmation failed. Check PIN and try again." },
              status: "error",
            },
          ],
          timestamp: new Date().toISOString(),
        },
      ]);
    }
  }, [conversationId, pendingToolId]);

  const handleRejectTool = useCallback(async (toolId: string) => {
    if (conversationId) {
      try {
        await chatApi.rejectTool(conversationId, toolId);
      } catch {
        // Silent fallback — still update local state
      }
    }
    setMessages((prev) => [
      ...prev,
      {
        id: createId(),
        role: "assistant",
        parts: [
          {
            type: "tool_result",
            tool_id: toolId,
            result: { message: "Action cancelled by user." },
            status: "cancelled",
          },
          { type: "text", text: "Action cancelled. Is there anything else I can help with?" },
        ],
        timestamp: new Date().toISOString(),
      },
    ]);
  }, [conversationId]);

  return (
    <div className="flex h-[calc(100vh-3.5rem)] flex-col">
      {/* Header */}
      <div className="flex shrink-0 items-center justify-between border-b border-border px-6 py-3">
        <div className="flex items-center gap-3">
          <div className="flex size-9 items-center justify-center rounded-full bg-violet-500/20">
            <Bot className="size-5 text-violet-400" />
          </div>
          <div>
            <h1 className="text-lg font-semibold">AI Trading Assistant</h1>
            <p className="text-xs text-muted-foreground">
              Ask about your portfolio, analyze strategies, or execute trades
            </p>
          </div>
        </div>

        <div className="flex items-center gap-3">
          {/* Connection status indicator */}
          <Badge
            variant="outline"
            className={cn(
              "gap-1.5 text-[10px] font-normal",
              connectionStatus === "connected"
                ? "border-profit/30 text-profit"
                : connectionStatus === "demo"
                  ? "border-warn/30 text-warn"
                  : "border-muted-foreground/30 text-muted-foreground",
            )}
          >
            <span
              className={cn(
                "h-1.5 w-1.5 rounded-full",
                connectionStatus === "connected"
                  ? "bg-profit"
                  : connectionStatus === "demo"
                    ? "bg-warn animate-pulse"
                    : "bg-muted-foreground animate-pulse",
              )}
            />
            {connectionStatus === "connected" ? "Connected" : connectionStatus === "demo" ? "Demo Mode" : "Checking..."}
          </Badge>

          <Tooltip>
            <TooltipTrigger asChild>
              <div className="flex items-center gap-1.5">
                <ShieldCheck className="size-3.5 text-profit" />
                <span className="text-xs text-muted-foreground">Safety tiers active</span>
              </div>
            </TooltipTrigger>
            <TooltipContent side="bottom" className="max-w-xs text-xs">
              <p className="font-medium mb-1">Tool Safety Tiers:</p>
              <p>T0 Read — No confirmation needed</p>
              <p>T1 Config — Inline confirm</p>
              <p>T2 Financial — PIN required</p>
              <p>T3 Emergency — PIN + typed phrase</p>
            </TooltipContent>
          </Tooltip>

          <Select value={provider} onValueChange={(v) => setProvider(v as AIProvider)}>
            <SelectTrigger className="w-48">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              {Object.entries(PROVIDER_LABELS).map(([key, label]) => (
                <SelectItem key={key} value={key}>
                  {label}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </div>
      </div>

      {/* Messages */}
      <ScrollArea className="flex-1 px-6" ref={scrollRef}>
        <div className="mx-auto max-w-3xl space-y-6 py-6">
          {messages.map((msg) => (
            <MessageBubble
              key={msg.id}
              message={msg}
              onConfirmTool={handleConfirmTool}
              onRejectTool={handleRejectTool}
            />
          ))}

          {isLoading && (
            <div className="flex gap-3">
              <div className="flex size-8 shrink-0 items-center justify-center rounded-full bg-violet-500/20">
                <Bot className="size-4 text-violet-400" />
              </div>
              <div className="flex items-center gap-2 rounded-lg bg-muted/50 px-4 py-2.5">
                <Loader2 className="size-4 animate-spin text-violet-400" />
                <span className="text-sm text-muted-foreground">Thinking...</span>
              </div>
            </div>
          )}
        </div>
      </ScrollArea>

      {/* Suggestions (show when no user messages yet) */}
      {messages.length <= 1 && (
        <div className="shrink-0 border-t border-border/50 px-6 py-3">
          <div className="mx-auto flex max-w-3xl flex-wrap gap-2">
            {SUGGESTIONS.map((s) => (
              <Button
                key={s}
                variant="outline"
                size="sm"
                className="text-xs"
                onClick={() => handleSuggestion(s)}
              >
                {s}
              </Button>
            ))}
          </div>
        </div>
      )}

      <Separator />

      {/* Input */}
      <div className="shrink-0 px-6 py-4">
        <div className="mx-auto flex max-w-3xl gap-2">
          <Input
            ref={inputRef}
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={handleKeyDown}
            placeholder="Ask anything about your portfolio..."
            disabled={isLoading}
            className="flex-1"
          />
          <Button onClick={handleSend} disabled={!input.trim() || isLoading} size="icon">
            {isLoading ? (
              <Loader2 className="size-4 animate-spin" />
            ) : (
              <Send className="size-4" />
            )}
          </Button>
        </div>
        <p className="mx-auto mt-2 max-w-3xl text-[10px] text-muted-foreground/50">
          AI responses may be inaccurate. All trading actions require explicit confirmation. Kill switch overrides AI.
        </p>
      </div>

      {/* PIN Challenge Dialog for T2/T3 tool confirmations */}
      <PinChallenge
        open={pinDialogOpen}
        onClose={() => { setPinDialogOpen(false); setPendingToolId(null); }}
        onSubmit={handlePinSubmit}
        title="Confirm Trading Action"
      />
    </div>
  );
}
