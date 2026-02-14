import { useState, FormEvent } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { strategiesApi } from "@/lib/api";
import { Button, Modal, Input, Select } from "@/components/ui";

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

export default function CreateStrategyModal({
  open,
  onClose,
}: CreateStrategyModalProps) {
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
      setError(
        err?.response?.data?.detail ?? "Failed to create strategy"
      );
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

    const symbols = symbolsStr
      .split(",")
      .map((s) => s.trim())
      .filter(Boolean);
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

    const riskBudget = initialCapital
      ? parseFloat(initialCapital)
      : 50_000;

    createMutation.mutate({
      name,
      strategy_type: strategyType,
      symbols,
      params,
      risk_budget: riskBudget,
    });
  }

  return (
    <Modal
      open={open}
      onClose={onClose}
      title="Create Strategy"
      size="lg"
      actions={
        <>
          <Button variant="secondary" onClick={onClose}>
            Cancel
          </Button>
          <Button
            onClick={handleSubmit}
            loading={createMutation.isPending}
            type="submit"
            form="create-strategy-form"
          >
            Create
          </Button>
        </>
      }
    >
      <form id="create-strategy-form" onSubmit={handleSubmit} className="space-y-4">
        <Input
          label="Name"
          value={name}
          onChange={(e) => setName(e.target.value)}
          placeholder="Strategy name"
          required
        />
        <Select
          label="Type"
          options={STRATEGY_TYPES}
          value={strategyType}
          onChange={(e) => setStrategyType(e.target.value)}
        />
        <Input
          label="Symbols"
          value={symbolsStr}
          onChange={(e) => setSymbolsStr(e.target.value)}
          placeholder="NIFTY, RELIANCE, TCS (comma-separated)"
          required
        />
        <div>
          <label className="mb-1.5 block text-sm font-medium text-slate-200">
            Parameters (JSON)
          </label>
          <textarea
            value={paramsJson}
            onChange={(e) => setParamsJson(e.target.value)}
            placeholder='{"ema_fast": 9, "ema_slow": 21}'
            rows={4}
            className="w-full rounded-lg border border-slate-700 bg-surface-800 px-3 py-2.5 text-slate-200 placeholder-slate-500 focus:outline-none focus:ring-2 focus:ring-indigo-500"
          />
        </div>
        <Input
          label="Initial Capital"
          type="number"
          value={initialCapital}
          onChange={(e) => setInitialCapital(e.target.value)}
          placeholder="100000"
          min={1}
          step={1000}
        />
        <Input
          label="Max Risk Per Trade %"
          type="number"
          value={maxRiskPerTrade}
          onChange={(e) => setMaxRiskPerTrade(e.target.value)}
          placeholder="2"
          min={0}
          max={100}
          step={0.1}
        />
        {error && (
          <p className="text-sm text-red-500" role="alert">
            {error}
          </p>
        )}
      </form>
    </Modal>
  );
}
