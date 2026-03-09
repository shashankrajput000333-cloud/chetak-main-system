import { useState, useEffect } from "react";
import { useQueryClient, useMutation } from "@tanstack/react-query";
import { toast } from "sonner";
import { strategiesApi } from "@/api/endpoints/strategies";
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogDescription,
  DialogFooter,
} from "@/components/ui/dialog";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import type { Strategy } from "@/types/strategy";

interface StrategyFormProps {
  strategy?: Strategy;
  open: boolean;
  onOpenChange: (open: boolean) => void;
}

export function StrategyForm({ strategy, open, onOpenChange }: StrategyFormProps) {
  const queryClient = useQueryClient();
  const isEditing = !!strategy;

  const [name, setName] = useState("");
  const [strategyType, setStrategyType] = useState("");
  const [symbolsText, setSymbolsText] = useState("");
  const [riskBudget, setRiskBudget] = useState("");
  const [maxPositionSize, setMaxPositionSize] = useState("");

  // Reset form when dialog opens or strategy changes
  useEffect(() => {
    if (open) {
      if (strategy) {
        setName(strategy.name);
        setStrategyType(strategy.strategy_type || strategy.type);
        setSymbolsText(strategy.symbols.join(", "));
        setRiskBudget(strategy.risk_budget?.toString() ?? "");
        setMaxPositionSize(strategy.max_position_size?.toString() ?? "");
      } else {
        setName("");
        setStrategyType("");
        setSymbolsText("");
        setRiskBudget("");
        setMaxPositionSize("");
      }
    }
  }, [open, strategy]);

  const createMutation = useMutation({
    mutationFn: strategiesApi.create,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["strategies"] });
      toast.success("Strategy created successfully");
      onOpenChange(false);
    },
    onError: () => {
      toast.error("Failed to create strategy");
    },
  });

  const updateMutation = useMutation({
    mutationFn: (data: Parameters<typeof strategiesApi.update>[1]) =>
      strategiesApi.update(strategy!.id, data),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["strategies"] });
      toast.success("Strategy updated successfully");
      onOpenChange(false);
    },
    onError: () => {
      toast.error("Failed to update strategy");
    },
  });

  const isPending = createMutation.isPending || updateMutation.isPending;

  function handleSubmit(e: React.FormEvent) {
    e.preventDefault();

    const trimmedName = name.trim();
    if (!trimmedName) {
      toast.error("Name is required");
      return;
    }

    const symbols = symbolsText
      .split(",")
      .map((s) => s.trim())
      .filter(Boolean);

    if (symbols.length === 0) {
      toast.error("At least one symbol is required");
      return;
    }

    if (isEditing) {
      updateMutation.mutate({
        name: trimmedName,
        risk_budget: riskBudget ? Number(riskBudget) : undefined,
      });
    } else {
      createMutation.mutate({
        name: trimmedName,
        strategy_type: strategyType.trim(),
        symbols,
        risk_budget: riskBudget ? Number(riskBudget) : undefined,
        max_position_size: maxPositionSize ? Number(maxPositionSize) : undefined,
      });
    }
  }

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="sm:max-w-md">
        <DialogHeader>
          <DialogTitle>{isEditing ? "Edit Strategy" : "New Strategy"}</DialogTitle>
          <DialogDescription>
            {isEditing
              ? "Update strategy configuration."
              : "Configure a new trading strategy."}
          </DialogDescription>
        </DialogHeader>

        <form onSubmit={handleSubmit} className="space-y-4">
          <div className="space-y-2">
            <Label htmlFor="strategy-name">Name</Label>
            <Input
              id="strategy-name"
              placeholder="My Strategy"
              value={name}
              onChange={(e) => setName(e.target.value)}
              required
            />
          </div>

          <div className="space-y-2">
            <Label htmlFor="strategy-type">Strategy Type</Label>
            <Input
              id="strategy-type"
              placeholder="ema_crossover"
              value={strategyType}
              onChange={(e) => setStrategyType(e.target.value)}
              readOnly={isEditing}
              className={isEditing ? "opacity-60 cursor-not-allowed" : ""}
            />
          </div>

          <div className="space-y-2">
            <Label htmlFor="strategy-symbols">Symbols</Label>
            <Input
              id="strategy-symbols"
              placeholder="NSE:RELIANCE, NSE:TCS, NSE:INFY"
              value={symbolsText}
              onChange={(e) => setSymbolsText(e.target.value)}
            />
            <p className="text-xs text-[var(--color-text-muted)]">
              Comma-separated list of symbols
            </p>
          </div>

          <div className="grid grid-cols-2 gap-4">
            <div className="space-y-2">
              <Label htmlFor="strategy-risk-budget">Risk Budget</Label>
              <Input
                id="strategy-risk-budget"
                type="number"
                placeholder="10000"
                value={riskBudget}
                onChange={(e) => setRiskBudget(e.target.value)}
                min={0}
                step="any"
              />
            </div>
            <div className="space-y-2">
              <Label htmlFor="strategy-max-position">Max Position Size</Label>
              <Input
                id="strategy-max-position"
                type="number"
                placeholder="5"
                value={maxPositionSize}
                onChange={(e) => setMaxPositionSize(e.target.value)}
                min={1}
                step="1"
                readOnly={isEditing}
                className={isEditing ? "opacity-60 cursor-not-allowed" : ""}
              />
            </div>
          </div>

          <DialogFooter>
            <Button
              type="button"
              variant="outline"
              onClick={() => onOpenChange(false)}
              disabled={isPending}
            >
              Cancel
            </Button>
            <Button type="submit" disabled={isPending}>
              {isPending
                ? isEditing
                  ? "Saving..."
                  : "Creating..."
                : isEditing
                  ? "Save Changes"
                  : "Create Strategy"}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
