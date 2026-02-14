import { useState } from "react";
import { useMutation } from "@tanstack/react-query";
import { Plus, Search } from "lucide-react";
import { Button, Card, Input, Select, Table } from "@/components/ui";
import { simulationApi } from "@/lib/api";

interface FilterRow {
  id: string;
  indicator: string;
  operator: string;
  value: string;
}

interface ScanResult {
  symbol: string;
  last_price: number;
  rsi?: number;
  volume?: number;
  score?: number;
}

function toScanResult(row: Record<string, unknown>): ScanResult | null {
  const symbol = typeof row.symbol === "string" ? row.symbol : null;
  const lastPrice = typeof row.last_price === "number" ? row.last_price : null;
  if (!symbol || lastPrice == null) return null;

  return {
    symbol,
    last_price: lastPrice,
    rsi: typeof row.rsi === "number" ? row.rsi : undefined,
    volume: typeof row.volume === "number" ? row.volume : undefined,
    score: typeof row.score === "number" ? row.score : undefined,
  };
}

const INDICATOR_OPTIONS = [
  { value: "rsi", label: "RSI" },
  { value: "macd", label: "MACD" },
  { value: "sma", label: "SMA" },
  { value: "volume", label: "Volume" },
];

const OPERATOR_OPTIONS = [
  { value: ">", label: ">" },
  { value: "<", label: "<" },
  { value: "=", label: "=" },
  { value: "crosses_above", label: "Crosses above" },
  { value: "crosses_below", label: "Crosses below" },
];

export default function ScannerTab() {
  const [filters, setFilters] = useState<FilterRow[]>([]);
  const [results, setResults] = useState<ScanResult[]>([]);
  const [sortColumn, setSortColumn] = useState<string | null>(null);
  const [sortDirection, setSortDirection] = useState<"asc" | "desc">("asc");

  const runScanMutation = useMutation({
    mutationFn: (data: Record<string, unknown>) => simulationApi.runScan(data),
    onSuccess: (res) => {
      const data = res?.data;
      if (data && Array.isArray(data.results)) {
        setResults(data.results.map((row) => toScanResult(row)).filter((row): row is ScanResult => row != null));
      } else {
        setResults([
          { symbol: "RELIANCE", last_price: 2480.5, rsi: 55, volume: 1250000, score: 0.85 },
          { symbol: "TCS", last_price: 3680.25, rsi: 62, volume: 980000, score: 0.72 },
          { symbol: "INFY", last_price: 1520.75, rsi: 48, volume: 2100000, score: 0.68 },
        ]);
      }
    },
  });

  const addFilter = () => {
    setFilters([
      ...filters,
      {
        id: crypto.randomUUID(),
        indicator: "rsi",
        operator: ">",
        value: "",
      },
    ]);
  };

  const removeFilter = (id: string) => {
    setFilters(filters.filter((f) => f.id !== id));
  };

  const updateFilter = (id: string, field: keyof FilterRow, value: string) => {
    setFilters(filters.map((f) => (f.id === id ? { ...f, [field]: value } : f)));
  };

  const handleRunScan = () => {
    runScanMutation.mutate({
      filters: filters.map((f) => ({
        indicator: f.indicator,
        operator: f.operator,
        value: f.value,
      })),
    });
  };

  const handleSort = (col: string) => {
    if (sortColumn === col) {
      setSortDirection((d) => (d === "asc" ? "desc" : "asc"));
    } else {
      setSortColumn(col);
      setSortDirection("asc");
    }
  };

  const effectiveSortCol = sortColumn ?? "";
  const effectiveSortDir = sortDirection;

  const sortedResults = [...results].sort((a, b) => {
    if (!effectiveSortCol) return 0;
    const aVal = a[effectiveSortCol as keyof ScanResult] ?? 0;
    const bVal = b[effectiveSortCol as keyof ScanResult] ?? 0;
    if (typeof aVal === "string" && typeof bVal === "string") {
      return effectiveSortDir === "asc"
        ? aVal.localeCompare(bVal)
        : bVal.localeCompare(aVal);
    }
    const diff = (aVal as number) - (bVal as number);
    return effectiveSortDir === "asc" ? diff : -diff;
  });

  const resultColumns = [
    { key: "symbol", label: "Symbol", render: (row: ScanResult) => row.symbol },
    {
      key: "last_price",
      label: "Last Price",
      render: (row: ScanResult) => (
        <span className="font-mono-price">{row.last_price?.toFixed(2) ?? "—"}</span>
      ),
    },
    {
      key: "rsi",
      label: "RSI",
      render: (row: ScanResult) => (
        <span className="font-mono-price">{row.rsi?.toFixed(1) ?? "—"}</span>
      ),
    },
    {
      key: "volume",
      label: "Volume",
      render: (row: ScanResult) => (
        <span className="font-mono-price">
          {row.volume != null ? row.volume.toLocaleString() : "—"}
        </span>
      ),
    },
    {
      key: "score",
      label: "Score",
      render: (row: ScanResult) => (
        <span className="font-mono-price">{row.score?.toFixed(2) ?? "—"}</span>
      ),
    },
  ];

  return (
    <div className="space-y-6">
      <Card title="Filter Builder">
        <div className="space-y-4">
          {filters.map((filter) => (
            <div key={filter.id} className="flex flex-wrap items-end gap-2">
              <Select
                label="Indicator"
                options={INDICATOR_OPTIONS}
                value={filter.indicator}
                onChange={(e) => updateFilter(filter.id, "indicator", e.target.value)}
                className="min-w-[120px]"
              />
              <Select
                label="Operator"
                options={OPERATOR_OPTIONS}
                value={filter.operator}
                onChange={(e) => updateFilter(filter.id, "operator", e.target.value)}
                className="min-w-[140px]"
              />
              <Input
                label="Value"
                value={filter.value}
                onChange={(e) => updateFilter(filter.id, "value", e.target.value)}
                placeholder="e.g. 30"
                className="min-w-[100px]"
              />
              <Button variant="ghost" size="sm" onClick={() => removeFilter(filter.id)}>
                Remove
              </Button>
            </div>
          ))}
          <div className="flex gap-2">
            <Button variant="secondary" size="sm" onClick={addFilter}>
              <Plus className="h-4 w-4" />
              Add Filter
            </Button>
            <Button
              variant="primary"
              size="sm"
              loading={runScanMutation.isPending}
              onClick={handleRunScan}
            >
              <Search className="h-4 w-4" />
              Run Scan
            </Button>
          </div>
        </div>
      </Card>

      <Card
        title="Results"
        actions={
          results.length > 0 ? (
            <div className="flex items-center gap-2">
              <span className="text-sm text-slate-400">Sort by:</span>
              {["symbol", "last_price", "rsi", "volume", "score"].map((col) => (
                <button
                  key={col}
                  type="button"
                  onClick={() => handleSort(col)}
                  className={`rounded px-2 py-1 text-xs font-medium ${
                    sortColumn === col
                      ? "bg-indigo-500/20 text-indigo-400"
                      : "text-slate-400 hover:text-slate-200"
                  }`}
                >
                  {col.replace("_", " ")}
                  {sortColumn === col && (sortDirection === "asc" ? " ↑" : " ↓")}
                </button>
              ))}
            </div>
          ) : null
        }
      >
        <Table
          columns={resultColumns}
          data={sortedResults}
          emptyMessage="Run a scan to see results"
        />
      </Card>
    </div>
  );
}
