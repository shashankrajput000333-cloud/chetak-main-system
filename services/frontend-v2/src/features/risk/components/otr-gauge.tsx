import { Activity } from "lucide-react";
import { RadialBarChart, RadialBar, ResponsiveContainer } from "recharts";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { SEBI_OTR_LIMIT } from "@/lib/constants";
import type { RiskMetrics } from "@/types/risk";

interface OTRGaugeProps {
  metrics: RiskMetrics;
}

export function OTRGauge({ metrics }: OTRGaugeProps) {
  const otrPct = Math.min((metrics.otr_current / metrics.otr_limit) * 100, 100);

  const fillColor =
    metrics.otr_current > 40
      ? "var(--color-loss)"
      : metrics.otr_current > 30
        ? "var(--color-warn)"
        : "var(--color-profit)";

  const chartData = [
    {
      name: "OTR",
      value: otrPct,
      fill: fillColor,
    },
  ];

  return (
    <Card className="border-[var(--color-border)] bg-[var(--color-surface-1)]">
      <CardHeader className="py-3">
        <CardTitle className="text-sm font-medium flex items-center gap-2">
          <Activity className="size-4" />
          OTR (Order-to-Trade)
        </CardTitle>
      </CardHeader>
      <CardContent className="space-y-2">
        {/* Gauge chart */}
        <div className="relative h-[160px]">
          <ResponsiveContainer width="100%" height="100%">
            <RadialBarChart
              cx="50%"
              cy="50%"
              innerRadius="60%"
              outerRadius="90%"
              startAngle={180}
              endAngle={0}
              data={chartData}
              barSize={14}
            >
              <RadialBar
                dataKey="value"
                cornerRadius={7}
                background={{ fill: "var(--color-surface-1)" }}
              />
            </RadialBarChart>
          </ResponsiveContainer>

          {/* Center label */}
          <div className="absolute inset-0 flex flex-col items-center justify-center pointer-events-none pt-4">
            <span
              className="text-3xl font-bold"
              style={{ color: fillColor }}
            >
              {metrics.otr_current.toFixed(1)}
            </span>
            <span className="text-xs text-[var(--color-text-muted)]">
              / {metrics.otr_limit}
            </span>
          </div>
        </div>

        {/* SEBI note */}
        <p className="text-center text-xs text-[var(--color-text-muted)]">
          SEBI OTR Limit: {SEBI_OTR_LIMIT}
        </p>
      </CardContent>
    </Card>
  );
}
