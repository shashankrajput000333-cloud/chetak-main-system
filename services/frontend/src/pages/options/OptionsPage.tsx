import { useState } from 'react';
import { useMutation } from '@tanstack/react-query';
import { TrendingUp, Calculator, BarChart3 } from 'lucide-react';
import { optionsApi } from '@/api/endpoints/options';
import type { GreeksRequest } from '@/api/endpoints/options';
import { useOptionsStore } from '@/stores/optionsStore';

function GreeksCalculator() {
  const [form, setForm] = useState<GreeksRequest>({
    spot: 20000, strike: 20000, time_to_expiry: 0.08,
    volatility: 0.15, option_type: 'CE', risk_free_rate: 0.065,
  });
  const { greeksResult, setGreeksResult } = useOptionsStore();
  const mutation = useMutation({
    mutationFn: (params: GreeksRequest) => optionsApi.computeGreeks(params),
    onSuccess: (data) => setGreeksResult(data),
  });
  const update = (key: keyof GreeksRequest, value: string) =>
    setForm((prev) => ({ ...prev, [key]: key === 'option_type' ? value : parseFloat(value) || 0 }));

  return (
    <div className="rounded-lg border border-slate-700 bg-slate-800 p-4">
      <h3 className="mb-3 flex items-center gap-2 text-sm font-semibold text-slate-200">
        <Calculator className="h-4 w-4 text-blue-400" /> Greeks Calculator
      </h3>
      <div className="grid grid-cols-2 gap-3 md:grid-cols-3">
        {(['spot', 'strike', 'time_to_expiry', 'volatility', 'risk_free_rate'] as const).map((key) => (
          <label key={key} className="text-xs text-slate-400">
            {key.replace(/_/g, ' ')}
            <input
              type="number" step="any" value={form[key] as number}
              onChange={(e) => update(key, e.target.value)}
              className="mt-1 w-full rounded border border-slate-600 bg-slate-900 px-2 py-1 text-sm text-slate-200"
            />
          </label>
        ))}
        <label className="text-xs text-slate-400">
          Type
          <select value={form.option_type} onChange={(e) => update('option_type', e.target.value)}
            className="mt-1 w-full rounded border border-slate-600 bg-slate-900 px-2 py-1 text-sm text-slate-200">
            <option value="CE">Call (CE)</option>
            <option value="PE">Put (PE)</option>
          </select>
        </label>
      </div>
      <button onClick={() => mutation.mutate(form)} disabled={mutation.isPending}
        className="mt-3 rounded bg-blue-600 px-4 py-1.5 text-sm font-medium text-white hover:bg-blue-500 disabled:opacity-50">
        {mutation.isPending ? 'Computing...' : 'Compute Greeks'}
      </button>
      {greeksResult && (
        <div className="mt-3 grid grid-cols-3 gap-2 text-center text-xs md:grid-cols-6">
          {(['delta', 'gamma', 'theta', 'vega', 'rho', 'price'] as const).map((g) => (
            <div key={g} className="rounded bg-slate-700 p-2">
              <div className="text-slate-400">{g}</div>
              <div className="font-mono text-slate-100">{greeksResult[g].toFixed(4)}</div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

function PayoffChart() {
  const { payoffResult } = useOptionsStore();
  if (!payoffResult || payoffResult.points.length === 0) {
    return (
      <div className="rounded-lg border border-slate-700 bg-slate-800 p-4 text-center text-sm text-slate-400">
        <BarChart3 className="mx-auto mb-2 h-8 w-8 text-slate-600" />
        Compute a payoff to see the chart
      </div>
    );
  }
  const maxPnl = Math.max(...payoffResult.points.map((p) => p.pnl));
  const minPnl = Math.min(...payoffResult.points.map((p) => p.pnl));
  const range = maxPnl - minPnl || 1;
  return (
    <div className="rounded-lg border border-slate-700 bg-slate-800 p-4">
      <h3 className="mb-3 text-sm font-semibold text-slate-200">Payoff Diagram</h3>
      <div className="flex h-48 items-end gap-px">
        {payoffResult.points.filter((_, i) => i % 4 === 0).map((p, i) => {
          const height = ((p.pnl - minPnl) / range) * 100;
          return (
            <div key={i} className="flex-1" title={`Spot: ₹${p.spot.toFixed(2)} | P&L: ₹${p.pnl.toFixed(2)}`}>
              <div className={`w-full ${p.pnl >= 0 ? 'bg-green-500' : 'bg-red-500'}`}
                style={{ height: `${Math.max(height, 1)}%` }} />
            </div>
          );
        })}
      </div>
      <div className="mt-2 flex justify-between text-xs text-slate-400">
        <span>Max Profit: <span className="text-green-400">₹{payoffResult.max_profit.toFixed(2)}</span></span>
        <span>Max Loss: <span className="text-red-400">₹{payoffResult.max_loss.toFixed(2)}</span></span>
        <span>Breakeven: {payoffResult.breakeven_points.map((b) => `₹${b.toFixed(2)}`).join(', ') || '—'}</span>
      </div>
    </div>
  );
}

export default function OptionsPage() {
  return (
    <div className="space-y-6">
      <h1 className="flex items-center gap-2 text-xl font-bold text-slate-100">
        <TrendingUp className="h-6 w-6 text-blue-400" /> Options Trading
      </h1>
      <div className="grid gap-6 lg:grid-cols-2">
        <GreeksCalculator />
        <PayoffChart />
      </div>
    </div>
  );
}
