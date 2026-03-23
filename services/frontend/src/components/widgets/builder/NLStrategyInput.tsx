/**
 * NLStrategyInput — Natural language strategy description input.
 *
 * Large textarea where user describes a strategy in plain English.
 * Submits to the chat API for NL parsing, then populates the
 * Strategy Preview Card with the parsed result.
 */
import { useState, useCallback, useEffect, useRef } from "react";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { cn } from "@/lib/utils";
import { useBuilderStore } from "./useBuilderStore";
import api from "@/api/client";
import type { ParsedStrategy } from "./types";

const PLACEHOLDER_EXAMPLES = [
  "Buy when RSI drops below 30 and MACD crosses above signal line, with 2% stop loss",
  "Sell when price breaks below VWAP with above-average volume in a downtrend",
  "Mean reversion: buy when Bollinger Band squeeze releases upward, exit at upper band",
  "Momentum strategy: buy on volume spike above 2x average when ADX > 25",
  "EMA crossover with 9/21 periods, take profit at 3%, trailing stop at 1.5%",
];

export function NLStrategyInput() {
  const [text, setText] = useState("");
  const [placeholderIdx, setPlaceholderIdx] = useState(0);
  const textareaRef = useRef<HTMLTextAreaElement>(null);

  const isParsing = useBuilderStore((s) => s.isParsing);
  const parseError = useBuilderStore((s) => s.parseError);
  const setIsParsing = useBuilderStore((s) => s.setIsParsing);
  const setParseError = useBuilderStore((s) => s.setParseError);
  const setParsedStrategy = useBuilderStore((s) => s.setParsedStrategy);

  // Rotate placeholder examples
  useEffect(() => {
    const interval = setInterval(() => {
      setPlaceholderIdx((prev) => (prev + 1) % PLACEHOLDER_EXAMPLES.length);
    }, 5000);
    return () => clearInterval(interval);
  }, []);

  const handleSubmit = useCallback(async () => {
    const trimmed = text.trim();
    if (!trimmed || isParsing) return;

    setIsParsing(true);
    setParseError(null);

    try {
      const res = await api.post<{
        conversation_id: string;
        message: {
          parts: Array<{
            type: string;
            text?: string;
            tool_name?: string;
            args?: Record<string, unknown>;
            result?: Record<string, unknown>;
          }>;
        };
      }>("/chat/message", {
        message: `Parse this strategy description and return a strategy configuration: ${trimmed}`,
        conversation_id: null,
      });

      // Extract strategy from response — look for tool_result with strategy data or text
      const parts = res.data.message?.parts ?? [];
      const toolResult = parts.find((p) => p.type === "tool_result");
      const textPart = parts.find((p) => p.type === "text");

      // Try to extract structured strategy from tool result
      if (toolResult?.result) {
        const result = toolResult.result as Record<string, unknown>;
        const parsed: ParsedStrategy = {
          type: (result.type as string) ?? "custom",
          name: (result.name as string) ?? trimmed.slice(0, 50),
          params: (result.params as Record<string, number | string | boolean>) ?? {},
          indicators: (result.indicators as string[]) ?? [],
          regimeAffinity: (result.regime_affinity as Record<string, number>) ?? {
            TRENDING_UP: 0.7,
            TRENDING_DOWN: 0.3,
            LOW_VOL: 0.5,
            HIGH_VOL: 0.4,
            CRISIS: 0.1,
          },
        };
        setParsedStrategy(parsed);
      } else {
        // Fallback: derive a reasonable strategy from the NL description
        const parsed = deriveStrategyFromDescription(trimmed, textPart?.text);
        setParsedStrategy(parsed);
      }
    } catch (err: unknown) {
      const message = err instanceof Error ? err.message : "Failed to parse strategy description";
      setParseError(message);
    } finally {
      setIsParsing(false);
    }
  }, [text, isParsing, setIsParsing, setParseError, setParsedStrategy]);

  const handleKeyDown = useCallback(
    (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
      if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) {
        e.preventDefault();
        handleSubmit();
      }
    },
    [handleSubmit],
  );

  return (
    <div className="space-y-4" data-testid="nl-strategy-input">
      <Card className="bg-[var(--color-surface-1)] border-[var(--color-surface-3)]">
        <CardContent className="p-4 space-y-4">
          {/* Textarea */}
          <div className="relative">
            <textarea
              ref={textareaRef}
              value={text}
              onChange={(e) => setText(e.target.value)}
              onKeyDown={handleKeyDown}
              placeholder={PLACEHOLDER_EXAMPLES[placeholderIdx]}
              disabled={isParsing}
              rows={6}
              className={cn(
                "w-full resize-none rounded-lg border bg-[var(--color-surface-2)] border-[var(--color-surface-3)]",
                "px-4 py-3 text-sm text-[var(--color-text-primary)]",
                "placeholder:text-[var(--color-text-muted)]",
                "focus:outline-none focus:border-[var(--color-primary)] focus:ring-1 focus:ring-[var(--color-primary)]",
                "transition-colors duration-150",
                isParsing && "opacity-60 cursor-not-allowed",
              )}
              data-testid="nl-textarea"
            />
            <div className="absolute bottom-2 right-2 text-[10px] text-[var(--color-text-muted)]">
              Ctrl+Enter to submit
            </div>
          </div>

          {/* Submit button */}
          <div className="flex items-center gap-3">
            <Button
              onClick={handleSubmit}
              disabled={!text.trim() || isParsing}
              data-testid="nl-submit-btn"
            >
              {isParsing ? "Parsing..." : "Parse Strategy"}
            </Button>

            {text.trim() && (
              <Button
                variant="ghost"
                size="sm"
                onClick={() => setText("")}
                disabled={isParsing}
                data-testid="nl-clear-btn"
              >
                Clear
              </Button>
            )}
          </div>

          {/* Loading state */}
          {isParsing && (
            <div className="space-y-2" data-testid="nl-loading">
              <Skeleton className="h-4 w-48 bg-[var(--color-surface-2)]" />
              <Skeleton className="h-4 w-64 bg-[var(--color-surface-2)]" />
              <Skeleton className="h-4 w-40 bg-[var(--color-surface-2)]" />
            </div>
          )}

          {/* Error state */}
          {parseError && (
            <div
              className="p-3 rounded-lg bg-[var(--color-loss-bg)] text-sm text-[var(--color-loss)]"
              data-testid="nl-error"
            >
              {parseError}
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  );
}

/**
 * Derive a reasonable strategy from NL description when the API
 * does not return structured tool_result data.
 */
function deriveStrategyFromDescription(
  description: string,
  _assistantText?: string,
): ParsedStrategy {
  const lower = description.toLowerCase();

  // Detect indicators mentioned
  const indicators: string[] = [];
  if (lower.includes("rsi")) indicators.push("RSI");
  if (lower.includes("macd")) indicators.push("MACD");
  if (lower.includes("ema") || lower.includes("crossover")) indicators.push("EMA");
  if (lower.includes("bollinger") || lower.includes("bb")) indicators.push("BB");
  if (lower.includes("vwap")) indicators.push("VWAP");
  if (lower.includes("volume")) indicators.push("Volume");
  if (lower.includes("adx")) indicators.push("ADX");
  if (lower.includes("atr")) indicators.push("ATR");
  if (indicators.length === 0) indicators.push("EMA"); // Default

  // Detect strategy type
  let type = "custom";
  if (lower.includes("mean reversion") || lower.includes("rsi")) type = "mean_reversion";
  else if (lower.includes("crossover") || lower.includes("ema")) type = "ema_crossover";
  else if (lower.includes("bollinger") || lower.includes("squeeze")) type = "bollinger_squeeze";
  else if (lower.includes("volume") || lower.includes("breakout")) type = "volume_breakout";
  else if (lower.includes("momentum") || lower.includes("adx")) type = "adx_momentum";
  else if (lower.includes("vwap")) type = "vwap_mean_reversion";

  // Extract numeric params
  const params: Record<string, number | string | boolean> = {};

  // Stop loss extraction
  const slMatch = lower.match(/(\d+(?:\.\d+)?)\s*%?\s*stop\s*loss/);
  if (slMatch) params.stop_loss_pct = parseFloat(slMatch[1]);

  // Take profit extraction
  const tpMatch = lower.match(/(\d+(?:\.\d+)?)\s*%?\s*(?:take\s*profit|target)/);
  if (tpMatch) params.take_profit_pct = parseFloat(tpMatch[1]);

  // RSI threshold extraction
  const rsiMatch = lower.match(/rsi\s*(?:below|under|<)\s*(\d+)/);
  if (rsiMatch) params.rsi_threshold = parseInt(rsiMatch[1], 10);

  // Period extraction
  const periodMatch = lower.match(/(\d+)\s*(?:period|day|bar)/);
  if (periodMatch) params.period = parseInt(periodMatch[1], 10);

  return {
    type,
    name: description.slice(0, 60).replace(/[^a-zA-Z0-9\s]/g, "").trim(),
    params,
    indicators,
    regimeAffinity: {
      TRENDING_UP: type.includes("momentum") ? 0.9 : 0.6,
      TRENDING_DOWN: type.includes("mean_reversion") ? 0.7 : 0.3,
      LOW_VOL: type.includes("mean_reversion") ? 0.8 : 0.5,
      HIGH_VOL: type.includes("breakout") ? 0.8 : 0.4,
      CRISIS: 0.1,
    },
  };
}
