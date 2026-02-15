import { useState } from 'react';
import { useMutation } from '@tanstack/react-query';
import { Repeat, Play } from 'lucide-react';
import { walkForwardApi } from '@/api/endpoints/walkForward';
import type { WalkForwardRequest, WalkForwardResponse } from '@/api/endpoints/walkForward';

function WalkForwardForm({ onResult }: { onResult: (r: WalkForwardResponse) => void }) {
  const [form, setForm] = useState<WalkForwardRequest>({
    strategy_name: '', symbols: ['NIFTY'], start_date: '2024-01-01',
    end_date: '2024-12-31', param_grid: {}, n_windows: 5, train_pct: 0.7,
    initial_capital: 1000000,
  });
  const mutation = useMutation({
    mutationFn: (params: WalkForwardRequest) => walkForwardApi.runAnalysis(params),
    onSuccess: (data) => onResult(data),
  });
  const update = (key: keyof WalkForwardRequest, value: string | number) =>
    setForm((prev) => ({ ...prev, [key]: value }));

  return (
    <div className="rounded-lg border border-slate-700 bg-slate-800 p-4">
      <h3 className="mb-3 text-sm font-semibold text-slate-200">Walk-Forward Config</h3>
      <div className="grid grid-cols-2 gap-3">
        <label className="text-xs text-slate-400">
          Strategy
          <input type="text" value={form.strategy_name} onChange={(e) => update('strategy_name', e.target.value)}
            className="mt-1 w-full rounded border border-slate-600 bg-slate-900 px-2 py-1 text-sm text-slate-200" />
        </label>
        <label className="text-xs text-slate-400">
          Symbols (comma)
          <input type="text" value={form.symbols.join(',')}
            onChange={(e) => setForm((prev) => ({ ...prev, symbols: e.target.value.split(',').map((s) => s.trim()) }))}
            className="mt-1 w-full rounded border border-slate-600 bg-slate-900 px-2 py-1 text-sm text-slate-200" />
        </label>
        <label className="text-xs text-slate-400">
          Start Date
          <input type="date" value={form.start_date} onChange={(e) => update('start_date', e.target.value)}
            className="mt-1 w-full rounded border border-slate-600 bg-slate-900 px-2 py-1 text-sm text-slate-200" />
        </label>
        <label className="text-xs text-slate-400">
          End Date
          <input type="date" value={form.end_date} onChange={(e) => update('end_date', e.target.value)}
            className="mt-1 w-full rounded border border-slate-600 bg-slate-900 px-2 py-1 text-sm text-slate-200" />
        </label>
        <label className="text-xs text-slate-400">
          Windows
          <input type="number" value={form.n_windows} onChange={(e) => update('n_windows', parseInt(e.target.value) || 5)}
            className="mt-1 w-full rounded border border-slate-600 bg-slate-900 px-2 py-1 text-sm text-slate-200" />
        </label>
        <label className="text-xs text-slate-400">
          Train %
          <input type="number" step="0.05" value={form.train_pct}
            onChange={(e) => update('train_pct', parseFloat(e.target.value) || 0.7)}
            className="mt-1 w-full rounded border border-slate-600 bg-slate-900 px-2 py-1 text-sm text-slate-200" />
        </label>
      </div>
      <button onClick={() => mutation.mutate(form)} disabled={mutation.isPending}
        className="mt-3 flex items-center gap-1 rounded bg-blue-600 px-4 py-1.5 text-sm font-medium text-white hover:bg-blue-500 disabled:opacity-50">
        <Play className="h-3 w-3" /> {mutation.isPending ? 'Running...' : 'Run Analysis'}
      </button>
    </div>
  );
}

function ResultsTable({ result }: { result: WalkForwardResponse | null }) {
  if (!result || result.windows.length === 0) {
    return (
      <div className="rounded-lg border border-slate-700 bg-slate-800 p-4 text-center text-sm text-slate-400">
        Run walk-forward analysis to see window results
      </div>
    );
  }
  return (
    <div className="rounded-lg border border-slate-700 bg-slate-800 p-4">
      <h3 className="mb-3 text-sm font-semibold text-slate-200">
        Window Results (Aggregated Sharpe: {result.aggregated_sharpe.toFixed(2)})
      </h3>
      <table className="w-full text-xs">
        <thead>
          <tr className="border-b border-slate-600 text-slate-400">
            <th className="px-2 py-1 text-left">Window</th>
            <th className="px-2 py-1 text-right">Train Sharpe</th>
            <th className="px-2 py-1 text-right">Test Sharpe</th>
          </tr>
        </thead>
        <tbody>
          {result.windows.map((w) => (
            <tr key={w.window_idx} className="border-b border-slate-700">
              <td className="px-2 py-1 text-slate-300">#{w.window_idx + 1}</td>
              <td className="px-2 py-1 text-right font-mono text-slate-200">{w.train_sharpe.toFixed(2)}</td>
              <td className={`px-2 py-1 text-right font-mono ${w.test_sharpe >= 0 ? 'text-green-400' : 'text-red-400'}`}>
                {w.test_sharpe.toFixed(2)}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export default function WalkForwardPage() {
  const [result, setResult] = useState<WalkForwardResponse | null>(null);
  return (
    <div className="space-y-6">
      <h1 className="flex items-center gap-2 text-xl font-bold text-slate-100">
        <Repeat className="h-6 w-6 text-blue-400" /> Walk-Forward Analysis
      </h1>
      <div className="grid gap-6 lg:grid-cols-2">
        <WalkForwardForm onResult={setResult} />
        <ResultsTable result={result} />
      </div>
    </div>
  );
}
