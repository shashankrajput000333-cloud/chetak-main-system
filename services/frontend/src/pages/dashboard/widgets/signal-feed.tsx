/**
 * Signal Feed Widget — real-time feed of AI trading signals with reasoning.
 * Each signal shows direction, confidence, and can be expanded for full reasoning.
 */
import { useState } from "react";
import { ScrollArea } from "@/components/ui/scroll-area";
import { Badge } from "@/components/ui/badge";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { SignalReasoning, type SignalData } from "@/components/trading/signal-reasoning";

// Demo signals — in production these come from WebSocket or API
const DEMO_SIGNALS: SignalData[] = [
  {
    id: "sig-1",
    symbol: "RELIANCE",
    direction: "BUY",
    confidence: 0.82,
    timestamp: Date.now() - 120_000,
    strategy: "EMA Crossover",
    acted: true,
    indicators: [
      { name: "EMA(9)", value: 2850.5, weight: 0.35 },
      { name: "EMA(21)", value: 2840.2, weight: 0.35 },
      { name: "RSI(14)", value: 58.3, weight: 0.15 },
      { name: "MACD Hist", value: 3.2, weight: 0.15 },
    ],
    regime: "trending",
    anomalyScore: 2.1,
    mlPenalty: 0.95,
  },
  {
    id: "sig-2",
    symbol: "TCS",
    direction: "SELL",
    confidence: 0.45,
    timestamp: Date.now() - 300_000,
    strategy: "Mean Reversion",
    acted: false,
    indicators: [
      { name: "Bollinger %B", value: 0.92, weight: 0.4 },
      { name: "RSI(14)", value: 72.1, weight: 0.3 },
      { name: "ATR%", value: 1.8, weight: 0.3 },
    ],
    regime: "ranging",
    anomalyScore: 3.8,
    mlPenalty: 0.42,
  },
];

export function SignalFeed() {
  const [filter, setFilter] = useState<string>("all");
  const signals = DEMO_SIGNALS;

  const filtered = filter === "all"
    ? signals
    : filter === "acted"
      ? signals.filter((s) => s.acted)
      : signals.filter((s) => !s.acted);

  return (
    <div className="flex h-full flex-col gap-2">
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-2">
          <Badge variant="outline" className="text-[10px]">
            {signals.length} signals
          </Badge>
        </div>
        <Select value={filter} onValueChange={setFilter}>
          <SelectTrigger className="h-6 w-24 text-[11px]">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value="all" className="text-xs">All</SelectItem>
            <SelectItem value="acted" className="text-xs">Acted</SelectItem>
            <SelectItem value="skipped" className="text-xs">Skipped</SelectItem>
          </SelectContent>
        </Select>
      </div>
      <ScrollArea className="flex-1">
        <div className="space-y-1">
          {filtered.map((signal) => (
            <SignalReasoning key={signal.id} signal={signal} />
          ))}
          {filtered.length === 0 && (
            <p className="py-4 text-center text-sm text-muted-foreground">
              No signals match filter
            </p>
          )}
        </div>
      </ScrollArea>
    </div>
  );
}
