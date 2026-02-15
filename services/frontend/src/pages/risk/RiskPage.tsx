import { useQuery } from '@tanstack/react-query';
import { Shield, AlertTriangle, PieChart, Activity } from 'lucide-react';
import { riskApi } from '@/api/endpoints/risk';

function VaRDashboard() {
  const { data, isLoading } = useQuery({
    queryKey: ['risk', 'var'],
    queryFn: () => riskApi.getVaR(),
  });
  if (isLoading) return <div className="text-sm text-slate-400">Loading VaR...</div>;
  if (!data) return null;
  return (
    <div className="rounded-lg border border-slate-700 bg-slate-800 p-4">
      <h3 className="mb-3 flex items-center gap-2 text-sm font-semibold text-slate-200">
        <AlertTriangle className="h-4 w-4 text-amber-400" /> Value at Risk
      </h3>
      <div className="grid grid-cols-2 gap-3">
        <div className="rounded bg-slate-700 p-3 text-center">
          <div className="text-xs text-slate-400">VaR 95%</div>
          <div className="text-lg font-mono text-red-400">₹{data.var_95.toFixed(2)}</div>
        </div>
        <div className="rounded bg-slate-700 p-3 text-center">
          <div className="text-xs text-slate-400">VaR 99%</div>
          <div className="text-lg font-mono text-red-400">₹{data.var_99.toFixed(2)}</div>
        </div>
        <div className="rounded bg-slate-700 p-3 text-center">
          <div className="text-xs text-slate-400">CVaR 95%</div>
          <div className="text-lg font-mono text-amber-400">₹{data.cvar_95.toFixed(2)}</div>
        </div>
        <div className="rounded bg-slate-700 p-3 text-center">
          <div className="text-xs text-slate-400">Portfolio Value</div>
          <div className="text-lg font-mono text-blue-400">₹{data.portfolio_value.toFixed(2)}</div>
        </div>
      </div>
    </div>
  );
}

function StressTestCards() {
  const { data, isLoading } = useQuery({
    queryKey: ['risk', 'stress'],
    queryFn: () => riskApi.runStressTest(),
  });
  if (isLoading) return <div className="text-sm text-slate-400">Running stress tests...</div>;
  if (!data || data.results.length === 0) {
    return <div className="text-sm text-slate-400">No stress test scenarios available.</div>;
  }
  return (
    <div className="rounded-lg border border-slate-700 bg-slate-800 p-4">
      <h3 className="mb-3 text-sm font-semibold text-slate-200">Stress Test Scenarios</h3>
      <div className="space-y-2">
        {data.results.map((r) => (
          <div key={r.scenario_name} className="flex items-center justify-between rounded bg-slate-700 px-3 py-2">
            <span className="text-sm text-slate-300">{r.scenario_name}</span>
            <div className="text-right">
              <span className={`text-sm font-mono ${r.impact < 0 ? 'text-red-400' : 'text-green-400'}`}>
                ₹{r.impact.toFixed(2)}
              </span>
              <span className="ml-2 text-xs text-slate-400">({r.impact_pct.toFixed(1)}%)</span>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}

function ConcentrationPanel() {
  const { data, isLoading } = useQuery({
    queryKey: ['risk', 'concentration'],
    queryFn: () => riskApi.getConcentration(),
  });
  if (isLoading) return <div className="text-sm text-slate-400">Checking concentration...</div>;
  if (!data) return null;
  return (
    <div className="rounded-lg border border-slate-700 bg-slate-800 p-4">
      <h3 className="mb-3 flex items-center gap-2 text-sm font-semibold text-slate-200">
        <PieChart className="h-4 w-4 text-blue-400" /> Concentration
      </h3>
      <div className="mb-2 flex items-center gap-2 text-sm">
        <span className="text-slate-400">HHI:</span>
        <span className="font-mono text-slate-200">{data.hhi.toFixed(0)}</span>
        {data.is_concentrated && (
          <span className="rounded bg-amber-500/20 px-2 py-0.5 text-xs text-amber-400">Concentrated</span>
        )}
      </div>
      {data.entries.length > 0 && (
        <div className="space-y-1">
          {data.entries.slice(0, 8).map((e) => (
            <div key={e.symbol} className="flex items-center justify-between text-xs">
              <span className="text-slate-300">{e.symbol}</span>
              <span className="text-slate-400">{e.weight_pct.toFixed(1)}%</span>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

function CorrelationPanel() {
  const { data, isLoading } = useQuery({
    queryKey: ['risk', 'correlations'],
    queryFn: () => riskApi.getCorrelations(),
  });
  if (isLoading) return <div className="text-sm text-slate-400">Computing correlations...</div>;
  if (!data) return null;
  return (
    <div className="rounded-lg border border-slate-700 bg-slate-800 p-4">
      <h3 className="mb-3 flex items-center gap-2 text-sm font-semibold text-slate-200">
        <Activity className="h-4 w-4 text-green-400" /> Correlations
      </h3>
      <div className="mb-2 text-xs text-slate-400">
        High correlation pairs: <span className="text-amber-400">{data.high_correlation_count}</span>
      </div>
      {data.pairs.length > 0 && (
        <div className="space-y-1">
          {data.pairs.slice(0, 10).map((p, i) => (
            <div key={i} className="flex items-center justify-between text-xs">
              <span className="text-slate-300">{p.symbol_a} / {p.symbol_b}</span>
              <span className={`font-mono ${Math.abs(p.correlation) > 0.7 ? 'text-amber-400' : 'text-slate-400'}`}>
                {p.correlation.toFixed(3)}
              </span>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

export default function RiskPage() {
  return (
    <div className="space-y-6">
      <h1 className="flex items-center gap-2 text-xl font-bold text-slate-100">
        <Shield className="h-6 w-6 text-blue-400" /> Risk Management
      </h1>
      <div className="grid gap-6 lg:grid-cols-2">
        <VaRDashboard />
        <StressTestCards />
        <ConcentrationPanel />
        <CorrelationPanel />
      </div>
    </div>
  );
}
