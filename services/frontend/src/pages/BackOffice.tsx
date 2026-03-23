import { useMemo, useCallback } from "react";
import { Tabs, TabsList, TabsTrigger, TabsContent } from "@/components/ui/tabs";
import {
  Card,
  CardHeader,
  CardTitle,
  CardContent,
  CardFooter,
} from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Separator } from "@/components/ui/separator";
import { Skeleton } from "@/components/ui/skeleton";
import { cn } from "@/lib/utils";
import {
  formatINR,
  formatINRDecimal,
  formatPnL,
  formatPercent,
} from "@/lib/formatters";
import { usePositions } from "@/hooks/queries/useTrading";
import { useReportPnL, useTaxSummary } from "@/hooks/queries/useReports";
import { useBrokers } from "@/hooks/queries/useBrokers";
import type { PnLEntry, TaxCategory } from "@/hooks/queries/useReports";
import { Download, FileText, Calculator, Building2, Landmark } from "lucide-react";

// ---------------------------------------------------------------------------
// Types for position/order data from backend
// ---------------------------------------------------------------------------
interface PositionRow {
  symbol: string;
  quantity: number;
  avg_price?: number;
  avg_entry?: number;
  ltp?: number;
  pnl?: number;
  pnl_percent?: number;
  side?: string;
  strategy_id?: string;
  broker?: string;
}

// ---------------------------------------------------------------------------
// Charges constants (Indian market standard rates)
// ---------------------------------------------------------------------------
const CHARGE_LABELS: Record<string, string> = {
  brokerage: "Brokerage",
  stt: "STT (Securities Transaction Tax)",
  exchange: "Exchange Turnover Charges",
  gst: "GST (18% on brokerage + exchange)",
  sebi: "SEBI Regulatory Fee",
  stamp: "Stamp Duty",
};

// ---------------------------------------------------------------------------
// CSV generation helper
// ---------------------------------------------------------------------------
function generateCSV(headers: string[], rows: string[][]): string {
  const headerLine = headers.join(",");
  const dataLines = rows.map((row) =>
    row.map((cell) => `"${String(cell).replace(/"/g, '""')}"`).join(","),
  );
  return [headerLine, ...dataLines].join("\n");
}

function downloadCSV(csv: string, filename: string) {
  const blob = new Blob([csv], { type: "text/csv;charset=utf-8;" });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  link.click();
  URL.revokeObjectURL(url);
}

// ---------------------------------------------------------------------------
// Sub-components
// ---------------------------------------------------------------------------

function LoadingSkeleton() {
  return (
    <div className="space-y-3 p-4" data-testid="loading-skeleton">
      <Skeleton className="h-4 w-48 bg-[var(--color-surface-2)]" />
      <Skeleton className="h-32 w-full bg-[var(--color-surface-2)]" />
      <Skeleton className="h-4 w-32 bg-[var(--color-surface-2)]" />
    </div>
  );
}

function PnLColor({ value }: { value: number }) {
  return (
    <span
      className={cn(
        "font-mono",
        value > 0 && "text-[var(--color-profit)]",
        value < 0 && "text-[var(--color-loss)]",
        value === 0 && "text-[var(--color-text-secondary)]",
      )}
    >
      {formatPnL(value)}
    </span>
  );
}

// ---------------------------------------------------------------------------
// Daily MTM Tab
// ---------------------------------------------------------------------------

function DailyMTMTab() {
  const { data: pnlData, isLoading: pnlLoading } = useReportPnL();
  const { data: positionsData, isLoading: posLoading } = usePositions();

  const isLoading = pnlLoading || posLoading;

  // Build MTM rows from PnL entries combined with positions
  const positions = (positionsData as PositionRow[] | undefined) ?? [];
  const pnlEntries: PnLEntry[] = pnlData?.entries ?? [];

  const mtmRows = useMemo(() => {
    // Merge PnL entries with position data for quantity/avg info
    const posMap = new Map(positions.map((p) => [p.symbol, p]));

    return pnlEntries.map((entry) => {
      const pos = posMap.get(entry.symbol);
      return {
        symbol: entry.symbol,
        qty: pos?.quantity ?? 0,
        buyAvg: pos?.avg_entry ?? pos?.avg_price ?? 0,
        sellAvg: pos?.ltp ?? 0,
        netQty: pos?.quantity ?? 0,
        mtmPnl: entry.unrealized_pnl,
        realizedPnl: entry.realized_pnl,
        charges: entry.charges,
      };
    });
  }, [pnlEntries, positions]);

  // Totals
  const totals = useMemo(() => {
    return mtmRows.reduce(
      (acc, row) => ({
        mtmPnl: acc.mtmPnl + row.mtmPnl,
        realizedPnl: acc.realizedPnl + row.realizedPnl,
        charges: acc.charges + row.charges,
      }),
      { mtmPnl: 0, realizedPnl: 0, charges: 0 },
    );
  }, [mtmRows]);

  // Charges breakdown from totals
  const totalCharges = pnlData?.total_charges ?? 0;
  const estimatedCharges = useMemo(() => {
    // Standard Indian market charge breakdown estimation
    const turnover = Math.abs(totals.realizedPnl + totals.mtmPnl) * 2; // approx
    return {
      brokerage: turnover * 0.0003, // 0.03% flat
      stt: turnover * 0.001, // 0.1% on sell side
      exchange: turnover * 0.0000345, // NSE charges
      gst: turnover * 0.0003 * 0.18, // 18% on brokerage
      sebi: turnover * 0.000001, // Rs 10 per crore
      stamp: turnover * 0.00003, // 0.003% on buy side
    };
  }, [totals]);

  const handleExportCSV = useCallback(() => {
    const headers = [
      "Symbol",
      "Qty",
      "Buy Avg",
      "Sell Avg",
      "Net Qty",
      "MTM P&L",
      "Realized P&L",
    ];
    const rows = mtmRows.map((row) => [
      row.symbol,
      String(row.qty),
      String(row.buyAvg),
      String(row.sellAvg),
      String(row.netQty),
      String(row.mtmPnl),
      String(row.realizedPnl),
    ]);
    const csv = generateCSV(headers, rows);
    const today = new Date().toISOString().slice(0, 10);
    downloadCSV(csv, `chetak-mtm-${today}.csv`);
  }, [mtmRows]);

  if (isLoading) return <LoadingSkeleton />;

  return (
    <div className="space-y-4" data-testid="tab-daily-mtm">
      {/* MTM Table */}
      <Card className="bg-[var(--color-surface-1)] border-[var(--color-surface-3)]">
        <CardHeader className="py-3 px-4 flex-row items-center justify-between">
          <CardTitle className="text-sm font-medium text-[var(--color-text-primary)]">
            Mark-to-Market Statement
          </CardTitle>
          <Button
            variant="outline"
            size="sm"
            onClick={handleExportCSV}
            data-testid="export-csv-btn"
          >
            <Download className="w-3.5 h-3.5" />
            Export CSV
          </Button>
        </CardHeader>
        <CardContent className="p-0">
          <div className="overflow-x-auto">
            <table className="w-full text-sm" data-testid="mtm-table">
              <thead>
                <tr className="border-b border-[var(--color-surface-3)] text-[var(--color-text-secondary)]">
                  <th className="px-4 py-2 text-left font-medium">Symbol</th>
                  <th className="px-4 py-2 text-right font-medium">Qty</th>
                  <th className="px-4 py-2 text-right font-medium">Buy Avg</th>
                  <th className="px-4 py-2 text-right font-medium">Sell Avg</th>
                  <th className="px-4 py-2 text-right font-medium">Net Qty</th>
                  <th className="px-4 py-2 text-right font-medium">MTM P&L</th>
                  <th className="px-4 py-2 text-right font-medium">
                    Realized P&L
                  </th>
                </tr>
              </thead>
              <tbody>
                {mtmRows.length === 0 ? (
                  <tr>
                    <td
                      colSpan={7}
                      className="px-4 py-8 text-center text-[var(--color-text-muted)]"
                    >
                      No trade data for today
                    </td>
                  </tr>
                ) : (
                  mtmRows.map((row) => (
                    <tr
                      key={row.symbol}
                      className="border-b border-[var(--color-surface-3)] hover:bg-[rgba(255,255,255,0.03)]"
                    >
                      <td className="px-4 py-2 font-mono text-[var(--color-text-primary)]">
                        {row.symbol}
                      </td>
                      <td className="px-4 py-2 text-right font-mono text-[var(--color-text-primary)]">
                        {row.qty}
                      </td>
                      <td className="px-4 py-2 text-right font-mono text-[var(--color-text-primary)]">
                        {formatINRDecimal(row.buyAvg)}
                      </td>
                      <td className="px-4 py-2 text-right font-mono text-[var(--color-text-primary)]">
                        {formatINRDecimal(row.sellAvg)}
                      </td>
                      <td className="px-4 py-2 text-right font-mono text-[var(--color-text-primary)]">
                        {row.netQty}
                      </td>
                      <td className="px-4 py-2 text-right">
                        <PnLColor value={row.mtmPnl} />
                      </td>
                      <td className="px-4 py-2 text-right">
                        <PnLColor value={row.realizedPnl} />
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
              {mtmRows.length > 0 && (
                <tfoot>
                  <tr className="border-t-2 border-[var(--color-surface-3)] font-semibold">
                    <td
                      className="px-4 py-2 text-[var(--color-text-primary)]"
                      colSpan={5}
                    >
                      Totals
                    </td>
                    <td className="px-4 py-2 text-right">
                      <PnLColor value={totals.mtmPnl} />
                    </td>
                    <td className="px-4 py-2 text-right">
                      <PnLColor value={totals.realizedPnl} />
                    </td>
                  </tr>
                </tfoot>
              )}
            </table>
          </div>
        </CardContent>
      </Card>

      {/* Charges Breakdown */}
      <Card
        className="bg-[var(--color-surface-1)] border-[var(--color-surface-3)]"
        data-testid="charges-card"
      >
        <CardHeader className="py-3 px-4">
          <CardTitle className="text-sm font-medium text-[var(--color-text-primary)]">
            Charges Breakdown (Today)
          </CardTitle>
        </CardHeader>
        <CardContent className="px-4 pb-2">
          <div className="space-y-2">
            {Object.entries(CHARGE_LABELS).map(([key, label]) => (
              <div key={key} className="flex items-center justify-between">
                <span className="text-sm text-[var(--color-text-secondary)]">
                  {label}
                </span>
                <span className="font-mono text-sm text-[var(--color-text-primary)]">
                  {formatINRDecimal(
                    estimatedCharges[key as keyof typeof estimatedCharges] ?? 0,
                  )}
                </span>
              </div>
            ))}
          </div>
        </CardContent>
        <CardFooter className="px-4 py-3 border-t border-[var(--color-surface-3)]">
          <div className="flex items-center justify-between w-full">
            <span className="text-sm font-semibold text-[var(--color-text-primary)]">
              Total Charges
            </span>
            <span className="font-mono text-sm font-semibold text-[var(--color-warn)]">
              {formatINRDecimal(totalCharges)}
            </span>
          </div>
        </CardFooter>
      </Card>
    </div>
  );
}

// ---------------------------------------------------------------------------
// Multi-Broker Tab
// ---------------------------------------------------------------------------

function MultiBrokerTab() {
  const { data: brokersData, isLoading: brokersLoading } = useBrokers();
  const { data: positionsData, isLoading: posLoading } = usePositions();

  const isLoading = brokersLoading || posLoading;
  const positions = (positionsData as PositionRow[] | undefined) ?? [];

  interface BrokerItem {
    broker: string;
    connected: boolean;
    composite_score: number;
  }
  const brokers = (brokersData as BrokerItem[] | undefined) ?? [];
  const BROKER_NAMES = ["fyers", "zerodha", "upstox", "shoonya"];

  // Group positions by broker (using broker field if available, else "fyers" default)
  const positionsByBroker = useMemo(() => {
    const grouped: Record<string, PositionRow[]> = {};
    for (const name of BROKER_NAMES) {
      grouped[name] = [];
    }
    for (const pos of positions) {
      const broker = pos.broker ?? "fyers";
      if (!grouped[broker]) grouped[broker] = [];
      grouped[broker].push(pos);
    }
    return grouped;
  }, [positions]);

  if (isLoading) return <LoadingSkeleton />;

  return (
    <div className="space-y-4" data-testid="tab-multi-broker">
      {BROKER_NAMES.map((brokerName) => {
        const brokerInfo = brokers.find((b) => b.broker === brokerName);
        const brokerPositions = positionsByBroker[brokerName] ?? [];
        const subtotal = brokerPositions.reduce(
          (sum, p) => sum + (p.pnl ?? 0),
          0,
        );

        return (
          <Card
            key={brokerName}
            className="bg-[var(--color-surface-1)] border-[var(--color-surface-3)]"
          >
            <CardHeader className="py-3 px-4 flex-row items-center justify-between">
              <div className="flex items-center gap-2">
                <Landmark className="w-4 h-4 text-[var(--color-text-secondary)]" />
                <CardTitle className="text-sm font-medium text-[var(--color-text-primary)] uppercase">
                  {brokerName}
                </CardTitle>
                <Badge
                  variant={brokerInfo?.connected ? "default" : "destructive"}
                  className="text-[10px]"
                >
                  {brokerInfo?.connected ? "Connected" : "Disconnected"}
                </Badge>
              </div>
              <span className="font-mono text-sm">
                <PnLColor value={subtotal} />
              </span>
            </CardHeader>
            <CardContent className="p-0">
              {brokerPositions.length === 0 ? (
                <div className="px-4 py-4 text-sm text-[var(--color-text-muted)]">
                  No positions with this broker
                </div>
              ) : (
                <table className="w-full text-sm">
                  <thead>
                    <tr className="border-b border-[var(--color-surface-3)] text-[var(--color-text-secondary)]">
                      <th className="px-4 py-2 text-left font-medium">
                        Symbol
                      </th>
                      <th className="px-4 py-2 text-right font-medium">Qty</th>
                      <th className="px-4 py-2 text-right font-medium">
                        Avg Price
                      </th>
                      <th className="px-4 py-2 text-right font-medium">LTP</th>
                      <th className="px-4 py-2 text-right font-medium">P&L</th>
                    </tr>
                  </thead>
                  <tbody>
                    {brokerPositions.map((pos) => (
                      <tr
                        key={pos.symbol}
                        className="border-b border-[var(--color-surface-3)] hover:bg-[rgba(255,255,255,0.03)]"
                      >
                        <td className="px-4 py-2 font-mono text-[var(--color-text-primary)]">
                          {pos.symbol}
                        </td>
                        <td className="px-4 py-2 text-right font-mono text-[var(--color-text-primary)]">
                          {pos.quantity}
                        </td>
                        <td className="px-4 py-2 text-right font-mono text-[var(--color-text-primary)]">
                          {formatINRDecimal(
                            pos.avg_entry ?? pos.avg_price ?? 0,
                          )}
                        </td>
                        <td className="px-4 py-2 text-right font-mono text-[var(--color-text-primary)]">
                          {formatINRDecimal(pos.ltp ?? 0)}
                        </td>
                        <td className="px-4 py-2 text-right">
                          <PnLColor value={pos.pnl ?? 0} />
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
            </CardContent>
          </Card>
        );
      })}
    </div>
  );
}

// ---------------------------------------------------------------------------
// Tax Summary Tab
// ---------------------------------------------------------------------------

function TaxSummaryTab() {
  const { data: taxData, isLoading } = useTaxSummary();
  const categories: TaxCategory[] = taxData?.categories ?? [];

  if (isLoading) return <LoadingSkeleton />;

  return (
    <div className="space-y-4" data-testid="tab-tax-summary">
      {/* Tax Categories */}
      <Card className="bg-[var(--color-surface-1)] border-[var(--color-surface-3)]">
        <CardHeader className="py-3 px-4">
          <div className="flex items-center gap-2">
            <Calculator className="w-4 h-4 text-[var(--color-text-secondary)]" />
            <CardTitle className="text-sm font-medium text-[var(--color-text-primary)]">
              Tax Computation Summary
            </CardTitle>
          </div>
          {taxData?.financial_year && (
            <Badge variant="outline" className="text-[10px] w-fit">
              FY {taxData.financial_year}
            </Badge>
          )}
        </CardHeader>
        <CardContent className="p-0">
          {categories.length === 0 ? (
            <div className="px-4 py-8 text-center text-[var(--color-text-muted)]">
              No tax computation data available
            </div>
          ) : (
            <table className="w-full text-sm" data-testid="tax-table">
              <thead>
                <tr className="border-b border-[var(--color-surface-3)] text-[var(--color-text-secondary)]">
                  <th className="px-4 py-2 text-left font-medium">Category</th>
                  <th className="px-4 py-2 text-right font-medium">
                    Gross P&L
                  </th>
                  <th className="px-4 py-2 text-right font-medium">
                    Net P&L
                  </th>
                  <th className="px-4 py-2 text-right font-medium">
                    Tax Rate
                  </th>
                  <th className="px-4 py-2 text-right font-medium">
                    Tax Amount
                  </th>
                </tr>
              </thead>
              <tbody>
                {categories.map((cat) => (
                  <tr
                    key={cat.category}
                    className="border-b border-[var(--color-surface-3)] hover:bg-[rgba(255,255,255,0.03)]"
                  >
                    <td className="px-4 py-2 text-[var(--color-text-primary)] font-medium">
                      {cat.category}
                    </td>
                    <td className="px-4 py-2 text-right">
                      <PnLColor value={cat.gross_pnl} />
                    </td>
                    <td className="px-4 py-2 text-right">
                      <PnLColor value={cat.net_pnl} />
                    </td>
                    <td className="px-4 py-2 text-right font-mono text-[var(--color-text-primary)]">
                      {formatPercent(cat.tax_rate_pct)}
                    </td>
                    <td className="px-4 py-2 text-right font-mono text-[var(--color-warn)]">
                      {formatINR(cat.tax_amount)}
                    </td>
                  </tr>
                ))}
              </tbody>
              <tfoot>
                <tr className="border-t-2 border-[var(--color-surface-3)] font-semibold">
                  <td className="px-4 py-2 text-[var(--color-text-primary)]">
                    Total
                  </td>
                  <td className="px-4 py-2" />
                  <td className="px-4 py-2 text-right">
                    <PnLColor value={taxData?.total_net_pnl ?? 0} />
                  </td>
                  <td className="px-4 py-2" />
                  <td className="px-4 py-2 text-right font-mono text-[var(--color-warn)]">
                    {formatINR(taxData?.total_tax ?? 0)}
                  </td>
                </tr>
              </tfoot>
            </table>
          )}
        </CardContent>
      </Card>

      {/* Turnover & Classification */}
      <Card className="bg-[var(--color-surface-1)] border-[var(--color-surface-3)]">
        <CardHeader className="py-3 px-4">
          <CardTitle className="text-sm font-medium text-[var(--color-text-primary)]">
            Income Classification
          </CardTitle>
        </CardHeader>
        <CardContent className="px-4 pb-4">
          <div className="space-y-3">
            {categories.map((cat) => (
              <div key={cat.category}>
                <div className="flex items-center justify-between mb-1">
                  <span className="text-sm text-[var(--color-text-secondary)]">
                    {cat.category}
                  </span>
                  <Badge
                    variant="outline"
                    className={cn(
                      "text-[10px]",
                      cat.category.includes("Speculative")
                        ? "border-[var(--color-warn)] text-[var(--color-warn)]"
                        : "border-[var(--color-primary)] text-[var(--color-primary)]",
                    )}
                  >
                    {cat.category.includes("Speculative")
                      ? "Speculative"
                      : "Non-Speculative"}
                  </Badge>
                </div>
                <div className="h-2 bg-[var(--color-surface-3)] rounded-full overflow-hidden">
                  <div
                    className={cn(
                      "h-full rounded-full transition-all",
                      cat.net_pnl >= 0
                        ? "bg-[var(--color-profit)]"
                        : "bg-[var(--color-loss)]",
                    )}
                    style={{
                      width: `${Math.min(100, Math.abs(cat.net_pnl) / Math.max(1, Math.abs(taxData?.total_net_pnl ?? 1)) * 100)}%`,
                    }}
                  />
                </div>
              </div>
            ))}
          </div>
        </CardContent>
      </Card>
    </div>
  );
}

// ---------------------------------------------------------------------------
// Main BackOffice Page
// ---------------------------------------------------------------------------

export default function BackOffice() {
  return (
    <div className="p-4 space-y-4" data-testid="page-backoffice">
      {/* Page header */}
      <div className="flex items-center gap-3">
        <Building2 className="w-5 h-5 text-[var(--color-primary)]" />
        <div>
          <h1 className="text-lg font-semibold text-[var(--color-text-primary)]">
            Back Office
          </h1>
          <p className="text-xs text-[var(--color-text-secondary)]">
            Trade reports, P&L statements, charges, and tax computation
          </p>
        </div>
      </div>

      <Separator className="bg-[var(--color-surface-3)]" />

      {/* Tab navigation */}
      <Tabs defaultValue="daily-mtm" data-testid="backoffice-tabs">
        <TabsList className="bg-[var(--color-surface-1)]">
          <TabsTrigger value="daily-mtm" data-testid="tab-trigger-mtm">
            <FileText className="w-3.5 h-3.5" />
            Daily MTM
          </TabsTrigger>
          <TabsTrigger
            value="multi-broker"
            data-testid="tab-trigger-multi-broker"
          >
            <Landmark className="w-3.5 h-3.5" />
            Multi-Broker
          </TabsTrigger>
          <TabsTrigger
            value="tax-summary"
            data-testid="tab-trigger-tax-summary"
          >
            <Calculator className="w-3.5 h-3.5" />
            Tax Summary
          </TabsTrigger>
        </TabsList>

        <TabsContent value="daily-mtm">
          <DailyMTMTab />
        </TabsContent>

        <TabsContent value="multi-broker">
          <MultiBrokerTab />
        </TabsContent>

        <TabsContent value="tax-summary">
          <TaxSummaryTab />
        </TabsContent>
      </Tabs>
    </div>
  );
}
