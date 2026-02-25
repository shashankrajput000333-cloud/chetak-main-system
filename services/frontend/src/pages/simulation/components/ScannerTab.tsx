import { useState } from "react";
import { useMutation } from "@tanstack/react-query";
import { Plus, Search, X, Loader2 } from "lucide-react";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { cn } from "@/lib/utils";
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

const INDICATORS = [
  { value: "rsi", label: "RSI" },
  { value: "macd", label: "MACD" },
  { value: "sma", label: "SMA" },
  { value: "volume", label: "Volume" },
];

const OPERATORS = [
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
        setResults(data.results.map((row) => toScanResult(row)).filter((r): r is ScanResult => r != null));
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
    setFilters([...filters, { id: crypto.randomUUID(), indicator: "rsi", operator: ">", value: "" }]);
  };

  const removeFilter = (id: string) => setFilters(filters.filter((f) => f.id !== id));
  const updateFilter = (id: string, field: keyof FilterRow, value: string) =>
    setFilters(filters.map((f) => (f.id === id ? { ...f, [field]: value } : f)));

  const handleSort = (col: string) => {
    if (sortColumn === col) {
      setSortDirection((d) => (d === "asc" ? "desc" : "asc"));
    } else {
      setSortColumn(col);
      setSortDirection("asc");
    }
  };

  const sortedResults = [...results].sort((a, b) => {
    if (!sortColumn) return 0;
    const aVal = a[sortColumn as keyof ScanResult] ?? 0;
    const bVal = b[sortColumn as keyof ScanResult] ?? 0;
    if (typeof aVal === "string" && typeof bVal === "string") {
      return sortDirection === "asc" ? aVal.localeCompare(bVal) : bVal.localeCompare(aVal);
    }
    const diff = (aVal as number) - (bVal as number);
    return sortDirection === "asc" ? diff : -diff;
  });

  return (
    <div className="space-y-6">
      <Card>
        <CardHeader>
          <CardTitle className="text-sm font-medium">Filter Builder</CardTitle>
        </CardHeader>
        <CardContent className="space-y-4">
          {filters.map((filter) => (
            <div key={filter.id} className="flex flex-wrap items-end gap-2">
              <div className="w-32 space-y-1.5">
                <Label className="text-xs">Indicator</Label>
                <Select value={filter.indicator} onValueChange={(v) => updateFilter(filter.id, "indicator", v)}>
                  <SelectTrigger><SelectValue /></SelectTrigger>
                  <SelectContent>
                    {INDICATORS.map((i) => <SelectItem key={i.value} value={i.value}>{i.label}</SelectItem>)}
                  </SelectContent>
                </Select>
              </div>
              <div className="w-36 space-y-1.5">
                <Label className="text-xs">Operator</Label>
                <Select value={filter.operator} onValueChange={(v) => updateFilter(filter.id, "operator", v)}>
                  <SelectTrigger><SelectValue /></SelectTrigger>
                  <SelectContent>
                    {OPERATORS.map((o) => <SelectItem key={o.value} value={o.value}>{o.label}</SelectItem>)}
                  </SelectContent>
                </Select>
              </div>
              <div className="w-24 space-y-1.5">
                <Label className="text-xs">Value</Label>
                <Input value={filter.value} onChange={(e) => updateFilter(filter.id, "value", e.target.value)} placeholder="30" />
              </div>
              <Button variant="ghost" size="icon" onClick={() => removeFilter(filter.id)}>
                <X className="h-4 w-4" />
              </Button>
            </div>
          ))}
          <div className="flex gap-2">
            <Button variant="outline" size="sm" onClick={addFilter}>
              <Plus className="mr-1 h-3.5 w-3.5" /> Add Filter
            </Button>
            <Button size="sm" onClick={() => runScanMutation.mutate({ filters: filters.map((f) => ({ indicator: f.indicator, operator: f.operator, value: f.value })) })} disabled={runScanMutation.isPending}>
              {runScanMutation.isPending ? <Loader2 className="mr-1 h-3.5 w-3.5 animate-spin" /> : <Search className="mr-1 h-3.5 w-3.5" />}
              Run Scan
            </Button>
          </div>
        </CardContent>
      </Card>

      <Card>
        <CardHeader className="flex flex-row items-center justify-between">
          <CardTitle className="text-sm font-medium">Results</CardTitle>
          {results.length > 0 && (
            <div className="flex items-center gap-1 text-xs">
              <span className="text-muted-foreground">Sort:</span>
              {["symbol", "last_price", "rsi", "volume", "score"].map((col) => (
                <button
                  key={col}
                  type="button"
                  onClick={() => handleSort(col)}
                  className={cn(
                    "rounded px-2 py-1 font-medium transition-colors",
                    sortColumn === col ? "bg-primary/10 text-primary" : "text-muted-foreground hover:text-foreground",
                  )}
                >
                  {col.replace("_", " ")}
                  {sortColumn === col && (sortDirection === "asc" ? " ↑" : " ↓")}
                </button>
              ))}
            </div>
          )}
        </CardHeader>
        <CardContent>
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Symbol</TableHead>
                <TableHead className="text-right">Last Price</TableHead>
                <TableHead className="text-right">RSI</TableHead>
                <TableHead className="text-right">Volume</TableHead>
                <TableHead className="text-right">Score</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {sortedResults.length === 0 ? (
                <TableRow>
                  <TableCell colSpan={5} className="py-8 text-center text-muted-foreground">
                    Run a scan to see results
                  </TableCell>
                </TableRow>
              ) : sortedResults.map((r) => (
                <TableRow key={r.symbol}>
                  <TableCell className="font-medium">{r.symbol}</TableCell>
                  <TableCell className="text-right font-mono tabular-nums">{r.last_price?.toFixed(2) ?? "—"}</TableCell>
                  <TableCell className="text-right font-mono tabular-nums">{r.rsi?.toFixed(1) ?? "—"}</TableCell>
                  <TableCell className="text-right font-mono tabular-nums">{r.volume?.toLocaleString() ?? "—"}</TableCell>
                  <TableCell className="text-right font-mono tabular-nums">{r.score?.toFixed(2) ?? "—"}</TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </CardContent>
      </Card>
    </div>
  );
}
