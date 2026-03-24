import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { formatINR, formatIST } from "@/lib/formatters";
import { Settings } from "lucide-react";
import type { Strategy } from "@/types/strategy";

interface StrategyInfoPanelProps {
  strategy: Strategy;
}

export function StrategyInfoPanel({ strategy }: StrategyInfoPanelProps) {
  return (
    <Card className="border-[var(--color-border)] bg-[var(--color-surface-1)] py-0">
      <CardHeader className="pb-0 pt-4">
        <CardTitle className="text-sm text-[var(--color-text-primary)]">Configuration</CardTitle>
      </CardHeader>
      <CardContent className="pt-3 pb-4 space-y-4">
        {/* Name + type + status */}
        <div className="flex items-center gap-2 flex-wrap">
          <span className="text-sm font-semibold text-[var(--color-text-primary)]">
            {strategy.name}
          </span>
          <Badge variant="secondary" className="text-[10px] px-1.5 py-0">
            {strategy.strategy_type || strategy.type}
          </Badge>
          <Badge
            variant={strategy.is_active ? "default" : "outline"}
            className={
              strategy.is_active
                ? "text-[10px] px-1.5 py-0 bg-[var(--color-profit)] text-white border-none"
                : "text-[10px] px-1.5 py-0 text-[var(--color-text-muted)]"
            }
          >
            {strategy.is_active ? "Active" : "Inactive"}
          </Badge>
        </div>

        {/* Symbols */}
        <div>
          <p className="text-xs text-[var(--color-text-muted)] mb-1.5">Symbols</p>
          <div className="flex flex-wrap gap-1">
            {strategy.symbols.length > 0 ? (
              strategy.symbols.map((sym) => (
                <Badge
                  key={sym}
                  variant="outline"
                  className="text-[10px] font-mono px-1.5 py-0 text-[var(--color-text-secondary)]"
                >
                  {sym}
                </Badge>
              ))
            ) : (
              <span className="text-xs text-[var(--color-text-muted)]">No symbols</span>
            )}
          </div>
        </div>

        {/* Key params */}
        <div>
          <p className="text-xs text-[var(--color-text-muted)] mb-1.5">Parameters</p>
          <table className="w-full text-xs">
            <tbody>
              <tr className="border-b border-[var(--color-border)]">
                <td className="py-1.5 text-[var(--color-text-muted)]">Max Position Size</td>
                <td className="py-1.5 text-right font-mono text-[var(--color-text-secondary)]">
                  {strategy.max_position_size}
                </td>
              </tr>
              <tr>
                <td className="py-1.5 text-[var(--color-text-muted)]">Risk Budget</td>
                <td className="py-1.5 text-right font-mono text-[var(--color-text-secondary)]">
                  {formatINR(strategy.risk_budget)}
                </td>
              </tr>
            </tbody>
          </table>
        </div>

        {/* Timestamps */}
        <div className="space-y-1 text-xs">
          <div className="flex justify-between">
            <span className="text-[var(--color-text-muted)]">Created</span>
            <span className="text-[var(--color-text-secondary)]">
              {strategy.created_at ? formatIST(strategy.created_at) : "\u2014"}
            </span>
          </div>
          <div className="flex justify-between">
            <span className="text-[var(--color-text-muted)]">Updated</span>
            <span className="text-[var(--color-text-secondary)]">
              {strategy.updated_at ? formatIST(strategy.updated_at) : "\u2014"}
            </span>
          </div>
        </div>

        {/* Edit button placeholder */}
        <Button variant="outline" size="sm" className="w-full" disabled>
          <Settings className="size-3.5" />
          Edit Strategy
        </Button>
      </CardContent>
    </Card>
  );
}
