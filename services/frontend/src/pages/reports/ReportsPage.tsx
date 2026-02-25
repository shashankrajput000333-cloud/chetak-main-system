import { useQuery, useMutation } from "@tanstack/react-query";
import { FileText, Download, Receipt, Landmark, Loader2 } from "lucide-react";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";
import { formatINR } from "@/lib/formatters";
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
      </div>
    </div>
  );
}
