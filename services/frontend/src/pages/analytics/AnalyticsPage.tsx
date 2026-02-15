import { useQuery } from '@tanstack/react-query';
import { BarChart3, Calendar } from 'lucide-react';
import { analyticsApi } from '@/api/endpoints/analytics';

function AttributionPanel() {
  const { data, isLoading } = useQuery({
    queryKey: ['analytics', 'attribution'],
    queryFn: () => analyticsApi.getAttribution(),
  });
  if (isLoading) return <div className="text-sm text-slate-400">Loading attribution...</div>;
  if (!data) return null;
  return (
    <div className="rounded-lg border border-slate-700 bg-slate-800 p-4">
      <h3 className="mb-3 text-sm font-semibold text-slate-200">P&L Attribution</h3>
      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
        <div className="rounded bg-slate-700 p-3 text-center">
          <div className="text-xs text-slate-400">Total P&L</div>
          <div className={`text-lg font-mono ${data.total_pnl >= 0 ? 'text-green-400' : 'text-red-400'}`}>
            ₹{data.total_pnl.toFixed(2)}
          </div>
        </div>
        <div className="rounded bg-slate-700 p-3 text-center">
          <div className="text-xs text-slate-400">Total Trades</div>
          <div className="text-lg font-mono text-slate-200">{data.total_trades}</div>
        </div>
        <div className="rounded bg-slate-700 p-3 text-center">
          <div className="text-xs text-slate-400">Win Rate</div>
          <div className="text-lg font-mono text-blue-400">{(data.win_rate * 100).toFixed(1)}%</div>
        </div>
        <div className="rounded bg-slate-700 p-3 text-center">
          <div className="text-xs text-slate-400">Sharpe</div>
          <div className="text-lg font-mono text-slate-200">{data.sharpe_ratio.toFixed(2)}</div>
        </div>
      </div>
      {data.by_strategy.length > 0 && (
        <div className="mt-4">
          <h4 className="mb-2 text-xs font-medium text-slate-400">By Strategy</h4>
          <div className="space-y-1">
            {data.by_strategy.map((s) => (
              <div key={s.strategy_id} className="flex items-center justify-between rounded bg-slate-700 px-3 py-1.5 text-xs">
                <span className="text-slate-300">{s.strategy_id}</span>
                <span className={`font-mono ${s.pnl >= 0 ? 'text-green-400' : 'text-red-400'}`}>
                  ₹{s.pnl.toFixed(2)}
                </span>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}

function MonthlyHeatmap() {
  const { data, isLoading } = useQuery({
    queryKey: ['analytics', 'monthly'],
    queryFn: () => analyticsApi.getMonthly(),
  });
  if (isLoading) return <div className="text-sm text-slate-400">Loading monthly data...</div>;
  if (!data || data.entries.length === 0) {
    return (
      <div className="rounded-lg border border-slate-700 bg-slate-800 p-4 text-center text-sm text-slate-400">
        <Calendar className="mx-auto mb-2 h-8 w-8 text-slate-600" />
        No monthly data available yet
      </div>
    );
  }
  return (
    <div className="rounded-lg border border-slate-700 bg-slate-800 p-4">
      <h3 className="mb-3 flex items-center gap-2 text-sm font-semibold text-slate-200">
        <Calendar className="h-4 w-4 text-blue-400" /> Monthly Returns
      </h3>
      <div className="space-y-1">
        {data.entries.map((e) => (
          <div key={`${e.year}-${e.month}`} className="flex items-center justify-between rounded bg-slate-700 px-3 py-1.5 text-xs">
            <span className="text-slate-300">{e.year}-{String(e.month).padStart(2, '0')}</span>
            <span className={`font-mono ${e.pnl >= 0 ? 'text-green-400' : 'text-red-400'}`}>
              ₹{e.pnl.toFixed(2)} ({e.return_pct.toFixed(1)}%)
            </span>
          </div>
        ))}
      </div>
    </div>
  );
}

export default function AnalyticsPage() {
  return (
    <div className="space-y-6">
      <h1 className="flex items-center gap-2 text-xl font-bold text-slate-100">
        <BarChart3 className="h-6 w-6 text-blue-400" /> Performance Analytics
      </h1>
      <div className="grid gap-6 lg:grid-cols-2">
        <AttributionPanel />
        <MonthlyHeatmap />
      </div>
    </div>
  );
}
