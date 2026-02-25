import { useState, type FormEvent } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { strategiesApi } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Loader2 } from "lucide-react";

const STRATEGY_TYPES = [
  { value: "momentum", label: "Momentum" },
  { value: "mean_reversion", label: "Mean Reversion" },
  { value: "scalping", label: "Scalping" },
  { value: "custom", label: "Custom" },
];

export interface CreateStrategyModalProps {
  open: boolean;
  onClose: () => void;
}

export default function CreateStrategyModal({ open, onClose }: CreateStrategyModalProps) {
  const queryClient = useQueryClient();
  const [name, setName] = useState("");
  const [strategyType, setStrategyType] = useState("momentum");
  const [symbolsStr, setSymbolsStr] = useState("");
  const [paramsJson, setParamsJson] = useState("{}");
  const [initialCapital, setInitialCapital] = useState("");
  const [maxRiskPerTrade, setMaxRiskPerTrade] = useState("");
  const [error, setError] = useState("");

  const createMutation = useMutation({
    mutationFn: (data: Parameters<typeof strategiesApi.create>[0]) =>
      strategiesApi.create(data),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["strategies"] });
      onClose();
      resetForm();
    },
    onError: (err: { response?: { data?: { detail?: string } } }) => {
      setError(err?.response?.data?.detail ?? "Failed to create strategy");
    },
  });

  function resetForm() {
    setName("");
    setStrategyType("momentum");
    setSymbolsStr("");
    setParamsJson("{}");
    setInitialCapital("");
    setMaxRiskPerTrade("");
    setError("");
  }

  function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setError("");

    const symbols = symbolsStr.split(",").map((s) => s.trim()).filter(Boolean);
    if (symbols.length === 0) {
      setError("At least one symbol is required");
      return;
    }

    let params: Record<string, unknown> = {};
    try {
      params = JSON.parse(paramsJson || "{}");
    } catch {
      setError("Invalid JSON in Parameters");
      return;
    }

    if (initialCapital) {
      const cap = parseFloat(initialCapital);
      if (!Number.isNaN(cap)) params.initial_capital = cap;
    }
    if (maxRiskPerTrade) {
      const risk = parseFloat(maxRiskPerTrade);
      if (!Number.isNaN(risk)) params.max_risk_per_trade_pct = risk;
    }

    createMutation.mutate({
      name,
      strategy_type: strategyType,
      symbols,
      params,
      risk_budget: initialCapital ? parseFloat(initialCapital) : 50_000,
    });
  }

  return (
    <Dialog open={open} onOpenChange={(isOpen) => { if (!isOpen) { onClose(); resetForm(); } }}>
      <DialogContent className="sm:max-w-lg">
        <DialogHeader>
          <DialogTitle>Create Strategy</DialogTitle>
          <DialogDescription>
            Configure a new trading strategy with symbols and parameters.
          </DialogDescription>
        </DialogHeader>

        <form id="create-strategy-form" onSubmit={handleSubmit} className="space-y-4">
          <div className="space-y-1.5">
            <Label htmlFor="strat-name">Name</Label>
            <Input
              id="strat-name"
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder="Strategy name"
              required
            />
          </div>

          <div className="space-y-1.5">
            <Label>Type</Label>
            <Select value={strategyType} onValueChange={setStrategyType}>
              <SelectTrigger>
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                {STRATEGY_TYPES.map((t) => (
                  <SelectItem key={t.value} value={t.value}>{t.label}</SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>

          <div className="space-y-1.5">
            <Label htmlFor="symbols">Symbols</Label>
            <Input
              id="symbols"
              value={symbolsStr}
              onChange={(e) => setSymbolsStr(e.target.value)}
              placeholder="NIFTY, RELIANCE, TCS (comma-separated)"
              required
            />
          </div>

          <div className="space-y-1.5">
            <Label htmlFor="params">Parameters (JSON)</Label>
            <textarea
              id="params"
              value={paramsJson}
              onChange={(e) => setParamsJson(e.target.value)}
              placeholder='{"ema_fast": 9, "ema_slow": 21}'
              rows={3}
              className="flex w-full rounded-md border border-input bg-transparent px-3 py-2 text-sm shadow-sm placeholder:text-muted-foreground focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-ring"
            />
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div className="space-y-1.5">
              <Label htmlFor="capital">Initial Capital</Label>
              <Input
                id="capital"
                type="number"
                value={initialCapital}
                onChange={(e) => setInitialCapital(e.target.value)}
                placeholder="100000"
                min={1}
                step={1000}
              />
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="risk-pct">Max Risk/Trade %</Label>
              <Input
                id="risk-pct"
                type="number"
                value={maxRiskPerTrade}
                onChange={(e) => setMaxRiskPerTrade(e.target.value)}
                placeholder="2"
                min={0}
                max={100}
                step={0.1}
              />
            </div>
          </div>

          {error && (
            <p className="text-sm text-destructive" role="alert">{error}</p>
          )}
        </form>

        <DialogFooter>
          <Button variant="outline" onClick={() => { onClose(); resetForm(); }}>
            Cancel
          </Button>
          <Button
            type="submit"
            form="create-strategy-form"
            disabled={createMutation.isPending}
          >
            {createMutation.isPending && <Loader2 className="mr-2 h-4 w-4 animate-spin" />}
            Create
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
