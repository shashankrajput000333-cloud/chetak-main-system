import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import {
  Receipt,
  IndianRupee,
  Calendar,
  PiggyBank,
  TrendingUp,
  AlertCircle,
  CheckCircle2,
  Minus,
} from "lucide-react";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Progress } from "@/components/ui/progress";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { cn } from "@/lib/utils";
import { formatINR, formatISTDate } from "@/lib/formatters";
import { taxApi } from "@/api/endpoints/tax";
import type { TaxCategory, AdvanceTaxQuarter } from "@/api/endpoints/tax";

const CATEGORY_LABELS: Record<string, { label: string; description: string }> = {
  intraday_speculative: {
    label: "Intraday (Speculative)",
    description: "Same-day equity trades — taxed as business income",
  },
  stcg_equity: {
    label: "STCG — Equity",
    description: "Delivery trades held < 12 months — flat 15% tax",
  },
  ltcg_equity: {
    label: "LTCG — Equity",
    description: "Delivery trades held > 12 months — 10% above 1L exemption",
  },
  business_non_speculative: {
    label: "F&O (Non-Speculative)",
    description: "Futures & Options — taxed as business income at slab rate",
  },
};

function TaxSummaryCards({
  totalPnl,
  totalTax,
  stt,
  brokerage,
  netPnl,
}: {
  totalPnl: number;
  totalTax: number;
  stt: number;
  brokerage: number;
  netPnl: number;
}) {
  return (
    <div className="grid grid-cols-2 gap-4 md:grid-cols-5">
      <Card>
        <CardContent className="py-4">
          <div className="flex items-center gap-2 text-sm text-muted-foreground">
            <TrendingUp className="h-4 w-4" /> Realized P&L
          </div>
          <p
            className={cn(
              "mt-1 text-xl font-semibold font-mono tabular-nums",
              totalPnl >= 0 ? "text-profit" : "text-loss",
            )}
          >
            {formatINR(totalPnl)}
          </p>
        </CardContent>
      </Card>
      <Card>
        <CardContent className="py-4">
          <div className="flex items-center gap-2 text-sm text-muted-foreground">
            <Receipt className="h-4 w-4" /> Est. Tax
          </div>
          <p className="mt-1 text-xl font-semibold font-mono tabular-nums text-loss">
            {formatINR(totalTax)}
          </p>
        </CardContent>
      </Card>
      <Card>
        <CardContent className="py-4">
          <div className="flex items-center gap-2 text-sm text-muted-foreground">
            <Minus className="h-4 w-4" /> STT Paid
          </div>
          <p className="mt-1 text-xl font-semibold font-mono tabular-nums text-muted-foreground">
            {formatINR(stt)}
          </p>
        </CardContent>
      </Card>
      <Card>
        <CardContent className="py-4">
          <div className="flex items-center gap-2 text-sm text-muted-foreground">
            <Minus className="h-4 w-4" /> Brokerage
          </div>
          <p className="mt-1 text-xl font-semibold font-mono tabular-nums text-muted-foreground">
            {formatINR(brokerage)}
          </p>
        </CardContent>
      </Card>
      <Card>
        <CardContent className="py-4">
          <div className="flex items-center gap-2 text-sm text-muted-foreground">
            <PiggyBank className="h-4 w-4" /> Net After Tax
          </div>
          <p
            className={cn(
              "mt-1 text-xl font-semibold font-mono tabular-nums",
              netPnl >= 0 ? "text-profit" : "text-loss",
            )}
          >
            {formatINR(netPnl)}
          </p>
        </CardContent>
      </Card>
    </div>
  );
}

function CategoryBreakdown({ categories }: { categories: TaxCategory[] }) {
  const maxPnl = Math.max(...categories.map((c) => Math.abs(c.realized_pnl)), 1);

  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-2 text-sm font-medium">
          <IndianRupee className="h-4 w-4" /> Tax Category Breakdown
        </CardTitle>
      </CardHeader>
      <CardContent className="space-y-4">
        {categories.map((cat) => {
          const info = CATEGORY_LABELS[cat.category] ?? {
            label: cat.label,
            description: "",
          };
          const barPct = (Math.abs(cat.realized_pnl) / maxPnl) * 100;
          const isProfit = cat.realized_pnl >= 0;

          return (
            <div key={cat.category} className="space-y-1.5">
              <div className="flex items-center justify-between">
                <div>
                  <span className="text-sm font-medium">{info.label}</span>
                  <span className="ml-2 text-xs text-muted-foreground">
                    ({cat.trade_count} trades)
                  </span>
                </div>
                <div className="flex items-center gap-3">
                  <Badge variant="outline" className="text-[10px] font-mono">
                    {(cat.tax_rate * 100).toFixed(0)}% rate
                  </Badge>
                  <span
                    className={cn(
                      "font-mono text-sm tabular-nums font-medium",
                      isProfit ? "text-profit" : "text-loss",
                    )}
                  >
                    {formatINR(cat.realized_pnl)}
                  </span>
                </div>
              </div>
              <div className="flex items-center gap-3">
                <div className="flex-1">
                  <div
                    className={cn(
                      "h-4 rounded",
                      isProfit ? "bg-profit/20" : "bg-loss/20",
                    )}
                    style={{ width: `${Math.max(barPct, 4)}%` }}
                  />
                </div>
                <span className="w-28 text-right text-xs text-muted-foreground">
                  Tax: <span className="font-mono text-loss">{formatINR(cat.estimated_tax)}</span>
                </span>
              </div>
              <p className="text-[11px] text-muted-foreground">
                {info.description}
              </p>
            </div>
          );
        })}
      </CardContent>
    </Card>
  );
}

function AdvanceTaxSchedule({ quarters }: { quarters: AdvanceTaxQuarter[] }) {
  if (quarters.length === 0) return null;

  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-2 text-sm font-medium">
          <Calendar className="h-4 w-4" /> Advance Tax Schedule
        </CardTitle>
      </CardHeader>
      <CardContent>
        <div className="space-y-3">
          {quarters.map((q) => (
            <div
              key={q.quarter}
              className={cn(
                "flex items-center gap-3 rounded-lg px-3 py-2",
                q.paid ? "bg-profit/5 border border-profit/20" : "bg-muted/50",
              )}
            >
              <div className="flex-1">
                <div className="flex items-center gap-2">
                  <span className="text-sm font-medium">{q.quarter}</span>
                  {q.paid ? (
                    <CheckCircle2 className="h-3.5 w-3.5 text-profit" />
                  ) : (
                    <AlertCircle className="h-3.5 w-3.5 text-warn" />
                  )}
                </div>
                <p className="text-xs text-muted-foreground">
                  Due: {formatISTDate(q.due_date)} — cumulative{" "}
                  {q.cumulative_pct}%
                </p>
              </div>
              <div className="text-right">
                <p className="font-mono text-sm tabular-nums font-medium">
                  {formatINR(q.amount_due)}
                </p>
                <Badge
                  variant="outline"
                  className={cn(
                    "text-[10px]",
                    q.paid ? "text-profit" : "text-warn",
                  )}
                >
                  {q.paid ? "Paid" : "Pending"}
                </Badge>
              </div>
            </div>
          ))}
        </div>
      </CardContent>
    </Card>
  );
}

function LTCGExemption({
  used,
  limit,
}: {
  used: number;
  limit: number;
}) {
  const pct = limit > 0 ? (used / limit) * 100 : 0;

  return (
    <Card>
      <CardHeader>
        <CardTitle className="text-sm font-medium">
          LTCG Exemption Usage (Section 112A)
        </CardTitle>
      </CardHeader>
      <CardContent>
        <div className="space-y-2">
          <div className="flex justify-between text-sm">
            <span className="text-muted-foreground">Used</span>
            <span className="font-mono tabular-nums">{formatINR(used)}</span>
          </div>
          <Progress
            value={Math.min(pct, 100)}
            className={cn(
              "h-2",
              pct >= 90
                ? "[&>div]:bg-loss"
                : pct >= 60
                  ? "[&>div]:bg-warn"
                  : "[&>div]:bg-profit",
            )}
          />
          <div className="flex justify-between text-xs text-muted-foreground">
            <span>0</span>
            <span>Limit: {formatINR(limit)}</span>
          </div>
          <p className="text-[11px] text-muted-foreground">
            LTCG up to {formatINR(limit)} per FY is exempt from tax on listed
            equity
          </p>
        </div>
      </CardContent>
    </Card>
  );
}

export default function TaxDashboardPage() {
  const currentFY = "2025-26";
  const [selectedFY, setSelectedFY] = useState(currentFY);

  const { data, isLoading } = useQuery({
    queryKey: ["tax-summary", selectedFY],
    queryFn: () => taxApi.getTaxSummary(selectedFY),
  });

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <h1 className="flex items-center gap-2 text-2xl font-semibold">
          <Receipt className="h-6 w-6" /> Tax Dashboard
        </h1>
        <Select value={selectedFY} onValueChange={setSelectedFY}>
          <SelectTrigger className="w-[140px]">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value="2025-26">FY 2025-26</SelectItem>
            <SelectItem value="2024-25">FY 2024-25</SelectItem>
            <SelectItem value="2023-24">FY 2023-24</SelectItem>
          </SelectContent>
        </Select>
      </div>

      {isLoading && (
        <Card>
          <CardContent className="py-8 text-center text-sm text-muted-foreground">
            Loading tax summary...
          </CardContent>
        </Card>
      )}

      {data && (
        <>
          <TaxSummaryCards
            totalPnl={data.total_realized_pnl}
            totalTax={data.total_estimated_tax}
            stt={data.total_stt_paid}
            brokerage={data.total_brokerage}
            netPnl={data.net_pnl_after_costs}
          />
          <div className="grid gap-6 lg:grid-cols-3">
            <div className="lg:col-span-2">
              <CategoryBreakdown categories={data.categories} />
            </div>
            <div className="space-y-6">
              <LTCGExemption
                used={data.ltcg_exemption_used}
                limit={data.ltcg_exemption_limit}
              />
              <AdvanceTaxSchedule quarters={data.advance_tax} />
            </div>
          </div>
        </>
      )}
    </div>
  );
}
