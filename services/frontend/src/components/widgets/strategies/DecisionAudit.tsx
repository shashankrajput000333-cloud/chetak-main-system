import { useState, useMemo } from "react";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { formatINR, formatISTTime, formatPercent } from "@/lib/formatters";
import { REGIME_CONFIG } from "@/lib/constants";
import { cn } from "@/lib/utils";
import type { TradeEntry } from "./types";

interface DecisionAuditProps {
  trades: TradeEntry[];
  isLoading?: boolean;
}

/**
 * DecisionAudit -- Expandable trade audit trail table.
 *
 * Each row shows: time, symbol, side, qty, price, P&L.
 * Expanding shows: indicator values, ML score, regime, risk check results,
 * sizing breakdown.
 */
export function DecisionAudit({ trades, isLoading }: DecisionAuditProps) {
  const [expandedId, setExpandedId] = useState<string | null>(null);

  const sortedTrades = useMemo(
    () =>
      [...trades].sort((a, b) => b.timestamp - a.timestamp),
    [trades],
  );

  if (isLoading) {
    return (
      <div className="space-y-2 p-3" data-testid="decision-audit-loading">
        {Array.from({ length: 5 }).map((_, i) => (
          <Skeleton
            key={i}
            className="h-12 w-full bg-[var(--color-surface-2)] rounded"
          />
        ))}
      </div>
    );
  }

  if (trades.length === 0) {
    return (
      <div
        className="flex items-center justify-center h-48 text-[var(--color-text-muted)] text-sm"
        data-testid="decision-audit-empty"
      >
        No trades to display
      </div>
    );
  }

  return (
    <div
      className="space-y-1 p-3 overflow-auto max-h-[500px]"
      data-testid="decision-audit"
    >
      {/* Header */}
      <div className="grid grid-cols-[100px_80px_50px_50px_80px_80px] gap-2 px-3 py-1 text-[10px] text-[var(--color-text-muted)] uppercase tracking-wider">
        <span>Time</span>
        <span>Symbol</span>
        <span>Side</span>
        <span>Qty</span>
        <span className="text-right">Price</span>
        <span className="text-right">P&L</span>
      </div>

      {sortedTrades.map((trade) => {
        const isExpanded = expandedId === trade.id;
        const pnl = trade.pnl ?? 0;

        return (
          <div key={trade.id}>
            {/* Summary row */}
            <div
              className={cn(
                "grid grid-cols-[100px_80px_50px_50px_80px_80px] gap-2 px-3 py-2 rounded",
                "cursor-pointer transition-colors duration-100",
                "hover:bg-[rgba(255,255,255,0.03)]",
                isExpanded && "bg-[rgba(255,255,255,0.03)]",
              )}
              onClick={() =>
                setExpandedId(isExpanded ? null : trade.id)
              }
              data-testid={`audit-row-${trade.id}`}
            >
              <span className="font-mono text-xs text-[var(--color-text-secondary)]">
                {formatISTTime(trade.timestamp)}
              </span>
              <span className="text-xs text-[var(--color-text-primary)] truncate">
                {trade.symbol}
              </span>
              <Badge
                className={cn(
                  "text-[10px] px-1 py-0",
                  trade.side === "BUY"
                    ? "bg-[rgba(0,200,83,0.15)] text-[var(--color-profit)]"
                    : "bg-[rgba(255,23,68,0.15)] text-[var(--color-loss)]",
                )}
              >
                {trade.side}
              </Badge>
              <span className="font-mono text-xs text-[var(--color-text-primary)]">
                {trade.quantity}
              </span>
              <span className="font-mono text-xs text-[var(--color-text-primary)] text-right">
                {formatINR(trade.entry_price)}
              </span>
              <span
                className={cn(
                  "font-mono text-xs text-right font-semibold",
                  pnl >= 0
                    ? "text-[var(--color-profit)]"
                    : "text-[var(--color-loss)]",
                )}
              >
                {trade.pnl != null ? formatINR(pnl) : "--"}
              </span>
            </div>

            {/* Expanded detail */}
            {isExpanded && (
              <Card
                className="mx-3 mb-2 bg-[var(--color-surface-1)] border-[var(--color-surface-3)]"
                data-testid={`audit-detail-${trade.id}`}
              >
                <CardContent className="p-3 grid grid-cols-2 gap-4 text-xs">
                  {/* Indicators */}
                  {trade.indicators &&
                    Object.keys(trade.indicators).length > 0 && (
                      <div>
                        <h4 className="text-[10px] uppercase tracking-wider text-[var(--color-text-muted)] mb-1">
                          Indicators at Signal
                        </h4>
                        <div className="space-y-0.5">
                          {Object.entries(trade.indicators).map(
                            ([key, val]) => (
                              <div
                                key={key}
                                className="flex justify-between"
                              >
                                <span className="text-[var(--color-text-secondary)]">
                                  {key}
                                </span>
                                <span className="font-mono text-[var(--color-text-primary)]">
                                  {typeof val === "number"
                                    ? val.toFixed(2)
                                    : String(val)}
                                </span>
                              </div>
                            ),
                          )}
                        </div>
                      </div>
                    )}

                  {/* ML + Regime */}
                  <div>
                    {trade.ml_score != null && (
                      <div className="mb-2">
                        <h4 className="text-[10px] uppercase tracking-wider text-[var(--color-text-muted)] mb-1">
                          ML Score
                        </h4>
                        <span className="font-mono text-[var(--color-text-primary)]">
                          {formatPercent(trade.ml_score * 100)}
                        </span>
                      </div>
                    )}
                    {trade.regime && (
                      <div className="mb-2">
                        <h4 className="text-[10px] uppercase tracking-wider text-[var(--color-text-muted)] mb-1">
                          Regime
                        </h4>
                        <Badge
                          className="text-[10px] px-1.5 py-0"
                          style={{
                            backgroundColor:
                              REGIME_CONFIG[trade.regime]?.bg ??
                              "rgba(136,136,160,0.15)",
                            color:
                              REGIME_CONFIG[trade.regime]?.color ?? "#8888a0",
                            borderColor: "transparent",
                          }}
                        >
                          {REGIME_CONFIG[trade.regime]?.label ?? trade.regime}
                        </Badge>
                      </div>
                    )}
                  </div>

                  {/* Risk Checks */}
                  {trade.risk_checks && trade.risk_checks.length > 0 && (
                    <div>
                      <h4 className="text-[10px] uppercase tracking-wider text-[var(--color-text-muted)] mb-1">
                        Risk Checks
                      </h4>
                      <div className="space-y-0.5">
                        {trade.risk_checks.map((check) => (
                          <div
                            key={check.name}
                            className="flex items-center gap-1.5"
                          >
                            <div
                              className={cn(
                                "w-1.5 h-1.5 rounded-full",
                                check.passed
                                  ? "bg-[var(--color-profit)]"
                                  : "bg-[var(--color-loss)]",
                              )}
                            />
                            <span className="text-[var(--color-text-secondary)]">
                              {check.name}
                            </span>
                            {check.detail && (
                              <span className="text-[var(--color-text-muted)] ml-auto font-mono">
                                {check.detail}
                              </span>
                            )}
                          </div>
                        ))}
                      </div>
                    </div>
                  )}

                  {/* Sizing */}
                  {trade.sizing && (
                    <div>
                      <h4 className="text-[10px] uppercase tracking-wider text-[var(--color-text-muted)] mb-1">
                        Position Sizing
                      </h4>
                      <div className="space-y-0.5">
                        <div className="flex justify-between">
                          <span className="text-[var(--color-text-secondary)]">
                            Method
                          </span>
                          <span className="font-mono text-[var(--color-text-primary)]">
                            {trade.sizing.method}
                          </span>
                        </div>
                        <div className="flex justify-between">
                          <span className="text-[var(--color-text-secondary)]">
                            Raw Qty
                          </span>
                          <span className="font-mono text-[var(--color-text-primary)]">
                            {trade.sizing.raw_qty}
                          </span>
                        </div>
                        <div className="flex justify-between">
                          <span className="text-[var(--color-text-secondary)]">
                            Final Qty
                          </span>
                          <span className="font-mono text-[var(--color-text-primary)]">
                            {trade.sizing.final_qty}
                          </span>
                        </div>
                        {trade.sizing.reason && (
                          <p className="text-[var(--color-text-muted)] mt-0.5">
                            {trade.sizing.reason}
                          </p>
                        )}
                      </div>
                    </div>
                  )}
                </CardContent>
              </Card>
            )}
          </div>
        );
      })}
    </div>
  );
}
