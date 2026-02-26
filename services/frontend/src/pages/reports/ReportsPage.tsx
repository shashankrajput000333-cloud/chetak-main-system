import { useQuery, useMutation } from "@tanstack/react-query";
import { FileText, Download, Receipt, Landmark, Loader2, Shield } from "lucide-react";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { Tooltip, TooltipContent, TooltipProvider, TooltipTrigger } from "@/components/ui/tooltip";
import { cn } from "@/lib/utils";
import { formatINR, formatISTTime } from "@/lib/formatters";
import { reportingApi } from "@/api/endpoints/reporting";
import { useReportingStore } from "@/stores/reportingStore";

function TradeExportPanel() {
  const { exportLoading, setExportLoading } = useReportingStore();
  const mutation = useMutation({
    mutationFn: () => reportingApi.exportTrades(),
    onMutate: () => setExportLoading(true),
    onSettled: () => setExportLoading(false),
    onSuccess: (blob) => {
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = "trades.csv";
      a.click();
      URL.revokeObjectURL(url);
    },
  });

  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-2 text-sm font-medium">
          <Download className="h-4 w-4" /> Trade Export
        </CardTitle>
      </CardHeader>
      <CardContent>
        <p className="mb-3 text-sm text-muted-foreground">Download trade log as CSV for SEBI compliance.</p>
        <Button onClick={() => mutation.mutate()} disabled={exportLoading}>
          {exportLoading && <Loader2 className="mr-2 h-4 w-4 animate-spin" />}
          Export CSV
        </Button>
      </CardContent>
    </Card>
  );
}

function PnLPanel() {
  const { data, isLoading } = useQuery({
    queryKey: ["reports", "pnl"],
    queryFn: () => reportingApi.getPnL(),
  });

  if (isLoading) return <Card><CardContent className="py-8 text-center text-sm text-muted-foreground">Loading P&L...</CardContent></Card>;
  if (!data) return null;

  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-2 text-sm font-medium">
          <Receipt className="h-4 w-4 text-profit" /> P&L Statement
        </CardTitle>
      </CardHeader>
      <CardContent>
        <div className="grid grid-cols-3 gap-3">
          <div className="rounded-lg bg-muted/50 p-3 text-center">
            <div className="text-xs text-muted-foreground">Realized</div>
            <div className={cn("text-lg font-mono tabular-nums", data.total_realized >= 0 ? "text-profit" : "text-loss")}>
              {formatINR(data.total_realized)}
            </div>
          </div>
          <div className="rounded-lg bg-muted/50 p-3 text-center">
            <div className="text-xs text-muted-foreground">Unrealized</div>
            <div className={cn("text-lg font-mono tabular-nums", data.total_unrealized >= 0 ? "text-profit" : "text-loss")}>
              {formatINR(data.total_unrealized)}
            </div>
          </div>
          <div className="rounded-lg bg-muted/50 p-3 text-center">
            <div className="text-xs text-muted-foreground">Charges</div>
            <div className="text-lg font-mono tabular-nums text-amber-400">{formatINR(data.total_charges)}</div>
          </div>
        </div>
      </CardContent>
    </Card>
  );
}

function TaxSummaryPanel() {
  const { data, isLoading } = useQuery({
    queryKey: ["reports", "tax"],
    queryFn: () => reportingApi.getTaxSummary(),
  });

  if (isLoading) return <Card><CardContent className="py-8 text-center text-sm text-muted-foreground">Computing tax...</CardContent></Card>;
  if (!data) return null;

  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-2 text-sm font-medium">
          <Landmark className="h-4 w-4 text-amber-400" /> Tax Summary
        </CardTitle>
      </CardHeader>
      <CardContent>
        {data.categories.length > 0 ? (
          <div className="space-y-1.5">
            {data.categories.map((c) => (
              <div key={c.category} className="flex items-center justify-between rounded-lg bg-muted/50 px-3 py-1.5 text-sm">
                <span>{c.category}</span>
                <span className="font-mono tabular-nums text-amber-400">{formatINR(c.tax_amount)} ({c.tax_rate_pct}%)</span>
              </div>
            ))}
            <div className="flex items-center justify-between border-t pt-2 text-sm">
              <span className="font-medium">Total Tax</span>
              <span className="font-mono tabular-nums text-amber-400">{formatINR(data.total_tax)}</span>
            </div>
          </div>
        ) : (
          <p className="py-4 text-center text-sm text-muted-foreground">No tax data available.</p>
        )}
      </CardContent>
    </Card>
  );
}

type AuditEventType =
  | "order_placed"
  | "order_filled"
  | "kill_switch_activated"
  | "risk_breach"
  | "strategy_started";

interface AuditEvent {
  id: string;
  timestamp: number;
  event_type: AuditEventType;
  details: string;
  algo_id: string;
  status: "success" | "warning" | "error";
}

const AUDIT_DEMO_DATA: AuditEvent[] = [
  {
    id: "ae-001",
    timestamp: Date.now() - 1000 * 60 * 2,
    event_type: "strategy_started",
    details: "momentum_rsi strategy activated for RELIANCE",
    algo_id: "ALGO-2024-001",
    status: "success",
  },
  {
    id: "ae-002",
    timestamp: Date.now() - 1000 * 60 * 5,
    event_type: "order_placed",
    details: "BUY 50 RELIANCE @ MKT — pre-trade risk pass",
    algo_id: "ALGO-2024-001",
    status: "success",
  },
  {
    id: "ae-003",
    timestamp: Date.now() - 1000 * 60 * 5.5,
    event_type: "order_filled",
    details: "BUY 50 RELIANCE filled @ ₹2,847.30 (avg)",
    algo_id: "ALGO-2024-001",
    status: "success",
  },
  {
    id: "ae-004",
    timestamp: Date.now() - 1000 * 60 * 18,
    event_type: "order_placed",
    details: "BUY 30 TCS @ MKT — pre-trade risk pass",
    algo_id: "ALGO-2024-002",
    status: "success",
  },
  {
    id: "ae-005",
    timestamp: Date.now() - 1000 * 60 * 18.5,
    event_type: "order_filled",
    details: "BUY 30 TCS filled @ ₹3,412.50 (avg)",
    algo_id: "ALGO-2024-002",
    status: "success",
  },
  {
    id: "ae-006",
    timestamp: Date.now() - 1000 * 60 * 35,
    event_type: "risk_breach",
    details: "OTR exceeded 40 — order throttled for breakout_vol",
    algo_id: "ALGO-2024-003",
    status: "warning",
  },
  {
    id: "ae-007",
    timestamp: Date.now() - 1000 * 60 * 52,
    event_type: "order_placed",
    details: "SELL 20 INFY @ LMT ₹1,780 — pre-trade risk pass",
    algo_id: "ALGO-2024-002",
    status: "success",
  },
  {
    id: "ae-008",
    timestamp: Date.now() - 1000 * 60 * 67,
    event_type: "kill_switch_activated",
    details: "Kill switch triggered by admin — all strategies halted",
    algo_id: "SYSTEM",
    status: "error",
  },
  {
    id: "ae-009",
    timestamp: Date.now() - 1000 * 60 * 90,
    event_type: "strategy_started",
    details: "breakout_vol strategy activated for NIFTY50",
    algo_id: "ALGO-2024-003",
    status: "success",
  },
  {
    id: "ae-010",
    timestamp: Date.now() - 1000 * 60 * 120,
    event_type: "risk_breach",
    details: "Max drawdown 3.2% breached intraday limit — position reduced",
    algo_id: "ALGO-2024-001",
    status: "warning",
  },
];

const EVENT_TYPE_STYLES: Record<AuditEventType, string> = {
  order_placed: "bg-blue-500/15 text-blue-400 border-blue-500/30",
  order_filled: "bg-emerald-500/15 text-emerald-400 border-emerald-500/30",
  kill_switch_activated: "bg-red-500/15 text-red-400 border-red-500/30",
  risk_breach: "bg-amber-500/15 text-amber-400 border-amber-500/30",
  strategy_started: "bg-purple-500/15 text-purple-400 border-purple-500/30",
};

const STATUS_STYLES: Record<AuditEvent["status"], string> = {
  success: "bg-emerald-500/15 text-emerald-400 border-emerald-500/30",
  warning: "bg-amber-500/15 text-amber-400 border-amber-500/30",
  error: "bg-red-500/15 text-red-400 border-red-500/30",
};

function AuditTrailPanel() {
  return (
    <Card className="col-span-full">
      <CardHeader className="flex flex-row items-center justify-between gap-2">
        <CardTitle className="flex items-center gap-2 text-sm font-medium">
          <Shield className="h-4 w-4 text-blue-400" /> SEBI Audit Trail
        </CardTitle>
        <TooltipProvider>
          <Tooltip>
            <TooltipTrigger asChild>
              <span>
                <Button size="sm" variant="outline" disabled className="cursor-not-allowed opacity-50">
                  <Download className="mr-2 h-3.5 w-3.5" />
                  Export Audit Log
                </Button>
              </span>
            </TooltipTrigger>
            <TooltipContent>Coming soon</TooltipContent>
          </Tooltip>
        </TooltipProvider>
      </CardHeader>
      <CardContent>
        <p className="mb-4 text-xs text-muted-foreground">
          Immutable event log of all order, risk, and system events — required for SEBI algorithmic trading compliance.
          Data shown is illustrative; live backend endpoint is pending.
        </p>
        <div className="rounded-md border">
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead className="w-36">Timestamp</TableHead>
                <TableHead className="w-44">Event Type</TableHead>
                <TableHead>Details</TableHead>
                <TableHead className="w-36">algo_id</TableHead>
                <TableHead className="w-24">Status</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {AUDIT_DEMO_DATA.map((event) => (
                <TableRow key={event.id}>
                  <TableCell className="font-mono text-xs text-muted-foreground">
                    {formatISTTime(event.timestamp)}
                  </TableCell>
                  <TableCell>
                    <Badge
                      variant="outline"
                      className={cn("text-xs", EVENT_TYPE_STYLES[event.event_type])}
                    >
                      {event.event_type}
                    </Badge>
                  </TableCell>
                  <TableCell className="text-xs text-muted-foreground">{event.details}</TableCell>
                  <TableCell className="font-mono text-xs">{event.algo_id}</TableCell>
                  <TableCell>
                    <Badge
                      variant="outline"
                      className={cn("text-xs capitalize", STATUS_STYLES[event.status])}
                    >
                      {event.status}
                    </Badge>
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </div>
      </CardContent>
    </Card>
  );
}

export default function ReportsPage() {
  return (
    <div className="space-y-6">
      <h1 className="flex items-center gap-2 text-2xl font-semibold">
        <FileText className="h-6 w-6" /> Reports
      </h1>
      <div className="grid gap-6 lg:grid-cols-2">
        <TradeExportPanel />
        <PnLPanel />
        <TaxSummaryPanel />
        <AuditTrailPanel />
      </div>
    </div>
  );
}
