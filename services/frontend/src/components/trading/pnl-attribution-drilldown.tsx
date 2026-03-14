/**
 * E13: PnL Attribution Drilldown — click-to-drill waterfall chart.
 * Glass Cockpit pattern: read-only P&L attribution with collapsible
 * drill levels from total -> by strategy -> by symbol.
 */
import { useState } from "react";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import {
  Accordion,
  AccordionContent,
  AccordionItem,
  AccordionTrigger,
} from "@/components/ui/accordion";
import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  Tooltip,
  ResponsiveContainer,
  Cell,
  ReferenceLine,
} from "recharts";
import { formatINR } from "@/lib/formatters";
import { cn } from "@/lib/utils";

export interface PnlAttributionData {
  total: number;
  byStrategy: { name: string; pnl: number }[];
  bySymbol: { symbol: string; pnl: number }[];
}

interface PnlAttributionDrilldownProps {
  data: PnlAttributionData;
  className?: string;
}

type DrillLevel = "strategy" | "symbol";

function WaterfallTooltip({
  active,
  payload,
  label,
}: {
  active?: boolean;
  payload?: { value: number }[];
  label?: string;
}) {
  if (!active || !payload?.[0]) return null;
  const val = payload[0].value;
  return (
    <div className="rounded-md border border-border/50 bg-card/95 px-3 py-1.5 shadow-lg backdrop-blur-sm">
      <p className="text-[11px] text-muted-foreground">{label}</p>
      <p
        className={cn(
          "font-mono text-sm font-semibold tabular-nums",
          val >= 0 ? "text-profit" : "text-loss",
        )}
      >
        {val >= 0 ? "+" : ""}
        {formatINR(val)}
      </p>
    </div>
  );
}

function WaterfallChart({
  items,
  nameKey,
}: {
  items: { name: string; pnl: number }[];
  nameKey: string;
}) {
  // Sort by absolute P&L descending for visual impact
  const sorted = [...items].sort((a, b) => Math.abs(b.pnl) - Math.abs(a.pnl));
  const chartData = sorted.map((item) => ({
    name: item.name,
    value: item.pnl,
  }));

  return (
    <div className="h-[160px]">
      <ResponsiveContainer width="100%" height="100%">
        <BarChart
          data={chartData}
          margin={{ top: 4, right: 4, bottom: 0, left: 4 }}
          layout="vertical"
        >
          <XAxis
            type="number"
            axisLine={false}
            tickLine={false}
            tick={{ fill: "#64748b", fontSize: 9 }}
            tickFormatter={(v: number) =>
              Math.abs(v) >= 1000
                ? `${(v / 1000).toFixed(0)}K`
                : `${v}`
            }
          />
          <YAxis
            type="category"
            dataKey="name"
            axisLine={false}
            tickLine={false}
            tick={{ fill: "#94a3b8", fontSize: 10 }}
            width={80}
          />
          <Tooltip content={<WaterfallTooltip />} />
          <ReferenceLine x={0} stroke="#475569" strokeWidth={0.5} />
          <Bar dataKey="value" radius={[0, 2, 2, 0]} barSize={16}>
            {chartData.map((entry) => (
              <Cell
                key={`${nameKey}-${entry.name}`}
                fill={entry.value >= 0 ? "#10b981" : "#ef4444"}
              />
            ))}
          </Bar>
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}

export function PnlAttributionDrilldown({ data, className }: PnlAttributionDrilldownProps) {
  const [defaultLevel] = useState<DrillLevel>("strategy");
  const isProfit = data.total >= 0;

  return (
    <Card className={cn("h-full flex flex-col", className)} data-testid="pnl-attribution-drilldown">
      <CardHeader className="pb-2">
        <CardTitle className="text-sm font-medium text-muted-foreground">
          P&L Attribution
        </CardTitle>
        <div className="flex items-center gap-2 pt-1">
          <span className="text-xs text-muted-foreground">Total:</span>
          <span
            className={cn(
              "font-mono text-lg font-bold tabular-nums",
              isProfit ? "text-profit" : "text-loss",
            )}
          >
            {isProfit ? "+" : ""}
            {formatINR(data.total)}
          </span>
        </div>
      </CardHeader>

      <CardContent className="flex-1 min-h-0 overflow-auto space-y-2">
        <Accordion type="multiple" defaultValue={[defaultLevel]}>
          {/* By Strategy drill level */}
          <AccordionItem value="strategy" className="border-border/40">
            <AccordionTrigger className="py-2 px-1 hover:no-underline">
              <div className="flex items-center gap-2">
                <span className="text-xs font-medium">By Strategy</span>
                <Badge variant="outline" className="text-[10px]">
                  {data.byStrategy.length}
                </Badge>
              </div>
            </AccordionTrigger>
            <AccordionContent className="px-1 pb-3">
              {data.byStrategy.length > 0 ? (
                <>
                  <WaterfallChart
                    items={data.byStrategy.map((s) => ({ name: s.name, pnl: s.pnl }))}
                    nameKey="strategy"
                  />
                  {/* Text summary below chart */}
                  <div className="mt-2 space-y-1">
                    {data.byStrategy
                      .sort((a, b) => b.pnl - a.pnl)
                      .map((s) => (
                        <div key={s.name} className="flex items-center justify-between text-xs">
                          <span className="text-muted-foreground truncate max-w-[160px]">{s.name}</span>
                          <span
                            className={cn(
                              "font-mono tabular-nums",
                              s.pnl >= 0 ? "text-profit" : "text-loss",
                            )}
                          >
                            {s.pnl >= 0 ? "+" : ""}
                            {formatINR(s.pnl)}
                          </span>
                        </div>
                      ))}
                  </div>
                </>
              ) : (
                <p className="text-xs text-muted-foreground text-center py-4">
                  No strategy data
                </p>
              )}
            </AccordionContent>
          </AccordionItem>

          {/* By Symbol drill level */}
          <AccordionItem value="symbol" className="border-border/40">
            <AccordionTrigger className="py-2 px-1 hover:no-underline">
              <div className="flex items-center gap-2">
                <span className="text-xs font-medium">By Symbol</span>
                <Badge variant="outline" className="text-[10px]">
                  {data.bySymbol.length}
                </Badge>
              </div>
            </AccordionTrigger>
            <AccordionContent className="px-1 pb-3">
              {data.bySymbol.length > 0 ? (
                <>
                  <WaterfallChart
                    items={data.bySymbol.map((s) => ({ name: s.symbol, pnl: s.pnl }))}
                    nameKey="symbol"
                  />
                  <div className="mt-2 space-y-1">
                    {data.bySymbol
                      .sort((a, b) => b.pnl - a.pnl)
                      .map((s) => (
                        <div key={s.symbol} className="flex items-center justify-between text-xs">
                          <span className="text-muted-foreground">{s.symbol}</span>
                          <span
                            className={cn(
                              "font-mono tabular-nums",
                              s.pnl >= 0 ? "text-profit" : "text-loss",
                            )}
                          >
                            {s.pnl >= 0 ? "+" : ""}
                            {formatINR(s.pnl)}
                          </span>
                        </div>
                      ))}
                  </div>
                </>
              ) : (
                <p className="text-xs text-muted-foreground text-center py-4">
                  No symbol data
                </p>
              )}
            </AccordionContent>
          </AccordionItem>
        </Accordion>
      </CardContent>
    </Card>
  );
}
