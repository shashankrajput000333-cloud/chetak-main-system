import { useQuery, useMutation } from '@tanstack/react-query';
import { FileText, Download, Receipt, Landmark } from 'lucide-react';
import { reportingApi } from '@/api/endpoints/reporting';
import { useReportingStore } from '@/stores/reportingStore';

function TradeExportPanel() {
  const { exportLoading, setExportLoading } = useReportingStore();
  const mutation = useMutation({
    mutationFn: () => reportingApi.exportTrades(),
    onMutate: () => setExportLoading(true),
    onSettled: () => setExportLoading(false),
    onSuccess: (blob) => {
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = 'trades.csv';
      a.click();
      URL.revokeObjectURL(url);
    },
  });
  return (
    <div className="rounded-lg border border-slate-700 bg-slate-800 p-4">
      <h3 className="mb-3 flex items-center gap-2 text-sm font-semibold text-slate-200">
        <Download className="h-4 w-4 text-blue-400" /> Trade Export
      </h3>
      <p className="mb-3 text-xs text-slate-400">Download trade log as CSV for SEBI compliance.</p>
      <button onClick={() => mutation.mutate()} disabled={exportLoading}
        className="rounded bg-blue-600 px-4 py-1.5 text-sm font-medium text-white hover:bg-blue-500 disabled:opacity-50">
        {exportLoading ? 'Exporting...' : 'Export CSV'}
      </button>
    </div>
  );
}

function PnLPanel() {
  const { data, isLoading } = useQuery({
    queryKey: ['reports', 'pnl'],
    queryFn: () => reportingApi.getPnL(),
  });
  if (isLoading) return <div className="text-sm text-slate-400">Loading P&L...</div>;
  if (!data) return null;
  return (
    <div className="rounded-lg border border-slate-700 bg-slate-800 p-4">
      <h3 className="mb-3 flex items-center gap-2 text-sm font-semibold text-slate-200">
        <Receipt className="h-4 w-4 text-green-400" /> P&L Statement
      </h3>
      <div className="grid grid-cols-3 gap-3">
        <div className="rounded bg-slate-700 p-3 text-center">
          <div className="text-xs text-slate-400">Realized</div>
          <div className={`text-lg font-mono ${data.total_realized >= 0 ? 'text-green-400' : 'text-red-400'}`}>
            ₹{data.total_realized.toFixed(2)}
          </div>
        </div>
        <div className="rounded bg-slate-700 p-3 text-center">
          <div className="text-xs text-slate-400">Unrealized</div>
          <div className={`text-lg font-mono ${data.total_unrealized >= 0 ? 'text-green-400' : 'text-red-400'}`}>
            ₹{data.total_unrealized.toFixed(2)}
          </div>
        </div>
        <div className="rounded bg-slate-700 p-3 text-center">
          <div className="text-xs text-slate-400">Charges</div>
          <div className="text-lg font-mono text-amber-400">₹{data.total_charges.toFixed(2)}</div>
        </div>
      </div>
    </div>
  );
}

function TaxSummaryPanel() {
  const { data, isLoading } = useQuery({
    queryKey: ['reports', 'tax'],
    queryFn: () => reportingApi.getTaxSummary(),
  });
  if (isLoading) return <div className="text-sm text-slate-400">Computing tax...</div>;
  if (!data) return null;
  return (
    <div className="rounded-lg border border-slate-700 bg-slate-800 p-4">
      <h3 className="mb-3 flex items-center gap-2 text-sm font-semibold text-slate-200">
        <Landmark className="h-4 w-4 text-amber-400" /> Tax Summary
      </h3>
      {data.categories.length > 0 ? (
        <div className="space-y-1">
          {data.categories.map((c) => (
            <div key={c.category} className="flex items-center justify-between rounded bg-slate-700 px-3 py-1.5 text-xs">
              <span className="text-slate-300">{c.category}</span>
              <span className="font-mono text-amber-400">₹{c.tax_amount.toFixed(2)} ({c.tax_rate_pct}%)</span>
            </div>
          ))}
          <div className="flex items-center justify-between border-t border-slate-600 px-3 pt-2 text-xs">
            <span className="font-medium text-slate-200">Total Tax</span>
            <span className="font-mono text-amber-400">₹{data.total_tax.toFixed(2)}</span>
          </div>
        </div>
      ) : (
        <p className="text-xs text-slate-400">No tax data available.</p>
      )}
    </div>
  );
}

export default function ReportsPage() {
  return (
    <div className="space-y-6">
      <h1 className="flex items-center gap-2 text-xl font-bold text-slate-100">
        <FileText className="h-6 w-6 text-blue-400" /> Reports
      </h1>
      <div className="grid gap-6 lg:grid-cols-2">
        <TradeExportPanel />
        <PnLPanel />
        <TaxSummaryPanel />
      </div>
    </div>
  );
}
