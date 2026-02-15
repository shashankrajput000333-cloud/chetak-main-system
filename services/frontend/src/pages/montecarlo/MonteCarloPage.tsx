import { useState } from 'react';
import { useMutation } from '@tanstack/react-query';
import { Dice1 as Dice } from 'lucide-react';
import { monteCarloApi } from '@/api/endpoints/monteCarlo';
import type { MonteCarloRequest, MonteCarloResponse } from '@/api/endpoints/monteCarlo';

function SimulationForm({ onResult }: { onResult: (r: MonteCarloResponse) => void }) {
  const [form, setForm] = useState<MonteCarloRequest>({
    trade_pnls: [],
    num_simulations: 1000,
    initial_capital: 1000000,
    ruin_threshold: 0.5,
    num_trades_forward: 500,
  });
  const [pnlInput, setPnlInput] = useState('100,-50,200,-30,150,-80,120,-40');

  const mutation = useMutation({
    mutationFn: (params: MonteCarloRequest) => monteCarloApi.runSimulation(params),
    onSuccess: (data) => onResult(data),
  });

  const handleRun = () => {
    const pnls = pnlInput.split(',').map((s) => parseFloat(s.trim())).filter((n) => !isNaN(n));
    mutation.mutate({ ...form, trade_pnls: pnls });
  };

  return (
    <div className="rounded-lg border border-slate-700 bg-slate-800 p-4">
      <h3 className="mb-3 text-sm font-semibold text-slate-200">Simulation Config</h3>
      <label className="mb-2 block text-xs text-slate-400">
        Trade P&Ls (comma-separated)
        <textarea value={pnlInput} onChange={(e) => setPnlInput(e.target.value)} rows={3}
          className="mt-1 w-full rounded border border-slate-600 bg-slate-900 px-2 py-1 text-sm text-slate-200" />
      </label>
      <div className="grid grid-cols-2 gap-3">
        {([['num_simulations', 'Simulations'], ['initial_capital', 'Initial Capital (₹)'],
           ['ruin_threshold', 'Ruin Threshold'], ['num_trades_forward', 'Trades Forward']] as const).map(([key, label]) => (
          <label key={key} className="text-xs text-slate-400">
            {label}
            <input type="number" step="any"
              value={form[key as keyof MonteCarloRequest] as number}
              onChange={(e) => setForm((prev) => ({ ...prev, [key]: parseFloat(e.target.value) || 0 }))}
              className="mt-1 w-full rounded border border-slate-600 bg-slate-900 px-2 py-1 text-sm text-slate-200" />
          </label>
        ))}
      </div>
      <button onClick={handleRun} disabled={mutation.isPending}
        className="mt-3 rounded bg-blue-600 px-4 py-1.5 text-sm font-medium text-white hover:bg-blue-500 disabled:opacity-50">
        {mutation.isPending ? 'Running...' : 'Run Monte Carlo'}
      </button>
    </div>
  );
}

function ResultsPanel({ result }: { result: MonteCarloResponse | null }) {
  if (!result) {
    return (
      <div className="rounded-lg border border-slate-700 bg-slate-800 p-4 text-center text-sm text-slate-400">
        <Dice className="mx-auto mb-2 h-8 w-8 text-slate-600" />
        Run a simulation to see results
      </div>
    );
  }
  return (
    <div className="rounded-lg border border-slate-700 bg-slate-800 p-4">
      <h3 className="mb-3 text-sm font-semibold text-slate-200">Results</h3>
      <div className="grid grid-cols-2 gap-3">
        <div className="rounded bg-slate-700 p-3 text-center">
          <div className="text-xs text-slate-400">Probability of Ruin</div>
          <div className={`text-lg font-mono ${result.probability_of_ruin > 0.3 ? 'text-red-400' : 'text-green-400'}`}>
            {(result.probability_of_ruin * 100).toFixed(1)}%
          </div>
        </div>
        <div className="rounded bg-slate-700 p-3 text-center">
          <div className="text-xs text-slate-400">Median Final Capital</div>
          <div className="text-lg font-mono text-blue-400">₹{result.median_final_capital.toFixed(0)}</div>
        </div>
        <div className="rounded bg-slate-700 p-3 text-center">
          <div className="text-xs text-slate-400">5th Percentile</div>
          <div className="text-lg font-mono text-red-400">₹{result.percentile_5.toFixed(0)}</div>
        </div>
        <div className="rounded bg-slate-700 p-3 text-center">
          <div className="text-xs text-slate-400">95th Percentile</div>
          <div className="text-lg font-mono text-green-400">₹{result.percentile_95.toFixed(0)}</div>
        </div>
      </div>
    </div>
  );
}

export default function MonteCarloPage() {
  const [result, setResult] = useState<MonteCarloResponse | null>(null);
  return (
    <div className="space-y-6">
      <h1 className="flex items-center gap-2 text-xl font-bold text-slate-100">
        <Dice className="h-6 w-6 text-blue-400" /> Monte Carlo Simulation
      </h1>
      <div className="grid gap-6 lg:grid-cols-2">
        <SimulationForm onResult={setResult} />
        <ResultsPanel result={result} />
      </div>
    </div>
  );
}
