import { useQuery } from "@tanstack/react-query";
import {
  PieChart,
  Pie,
  Cell,
  ResponsiveContainer,
  Tooltip,
  Legend,
} from "recharts";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { intelligenceApi } from "@/lib/api";

interface AllocationData {
  total_budget: number;
  active_capital: number;
  cash: number;
  by_strategy_type: Record<string, number>;
  regime: string;
}

const COLORS = [
  "#10b981",
  "#3b82f6",
  "#f59e0b",
  "#ef4444",
  "#8b5cf6",
  "#ec4899",
  "#06b6d4",
  "#84cc16",
  "#f97316",
  "#6366f1",
];

export default function AllocationChart() {
  const { data: allocation } = useQuery({
    queryKey: ["intelligence", "allocation"],
    queryFn: async () => {
      const res = await intelligenceApi.getAllocation();
      return res.data as AllocationData;
    },
    refetchInterval: 60_000,
  });

  if (!allocation) return null;

  const chartData = Object.entries(allocation.by_strategy_type).map(
    ([name, value]) => ({
      name,
      value: Math.round(value),
    }),
  );
  if (allocation.cash > 0) {
    chartData.push({ name: "Cash", value: Math.round(allocation.cash) });
  }

  const formatINR = (v: number) => `₹${(v / 100_000).toFixed(1)}L`;

  return (
    <Card>
      <CardHeader className="pb-2">
        <CardTitle className="text-sm font-medium">
          Capital Allocation
        </CardTitle>
      </CardHeader>
      <CardContent>
        <div className="flex items-center gap-6">
          <div className="h-48 w-48">
            <ResponsiveContainer width="100%" height="100%">
              <PieChart>
                <Pie
                  data={chartData}
                  cx="50%"
                  cy="50%"
                  innerRadius={40}
                  outerRadius={70}
                  paddingAngle={2}
                  dataKey="value"
                >
                  {chartData.map((_, i) => (
                    <Cell key={i} fill={COLORS[i % COLORS.length]} />
                  ))}
                </Pie>
                <Tooltip formatter={(v: number) => formatINR(v)} />
                <Legend />
              </PieChart>
            </ResponsiveContainer>
          </div>
          <div className="space-y-2 text-sm">
            <div>
              <span className="text-muted-foreground">Active: </span>
              <span className="font-mono font-medium text-emerald-500">
                {formatINR(allocation.active_capital)}
              </span>
            </div>
            <div>
              <span className="text-muted-foreground">Cash: </span>
              <span className="font-mono font-medium">
                {formatINR(allocation.cash)}
              </span>
            </div>
            <div>
              <span className="text-muted-foreground">Total: </span>
              <span className="font-mono font-medium">
                {formatINR(allocation.total_budget)}
              </span>
            </div>
            <div>
              <span className="text-muted-foreground">Regime: </span>
              <span className="font-mono">{allocation.regime}</span>
            </div>
          </div>
        </div>
      </CardContent>
    </Card>
  );
}
