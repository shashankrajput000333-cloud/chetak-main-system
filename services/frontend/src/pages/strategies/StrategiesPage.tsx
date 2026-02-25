import { useState } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { useNavigate } from "react-router-dom";
import { strategiesApi } from "@/lib/api";
import type { Strategy } from "@/lib/types";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Switch } from "@/components/ui/switch";
import { Skeleton } from "@/components/ui/skeleton";
import { ToggleGroup, ToggleGroupItem } from "@/components/ui/toggle-group";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { Plus, Pencil, Trash2, LayoutGrid, List, Activity } from "lucide-react";
import { cn } from "@/lib/utils";
import CreateStrategyModal from "./components/CreateStrategyModal";

export default function StrategiesPage() {
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [createModalOpen, setCreateModalOpen] = useState(false);
  const [view, setView] = useState<"card" | "table">("card");

  const { data: strategiesRes, isLoading } = useQuery({
    queryKey: ["strategies"],
    queryFn: () => strategiesApi.list(),
  });

  const deleteMutation = useMutation({
    mutationFn: (id: string) => strategiesApi.delete(id),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["strategies"] }),
  });

  const strategies: Strategy[] = strategiesRes?.data ?? [];

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <h1 className="text-2xl font-semibold">Strategies</h1>
        <div className="flex items-center gap-2">
          <ToggleGroup type="single" value={view} onValueChange={(v) => v && setView(v as "card" | "table")}>
            <ToggleGroupItem value="card" size="sm"><LayoutGrid className="h-4 w-4" /></ToggleGroupItem>
            <ToggleGroupItem value="table" size="sm"><List className="h-4 w-4" /></ToggleGroupItem>
          </ToggleGroup>
          <Button onClick={() => setCreateModalOpen(true)} size="sm">
            <Plus className="mr-1 h-4 w-4" />
            Create
          </Button>
        </div>
      </div>

      {isLoading ? (
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {Array.from({ length: 6 }).map((_, i) => (
            <Skeleton key={i} className="h-40 rounded-lg" />
          ))}
        </div>
      ) : view === "card" ? (
        /* Card View */
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {strategies.length === 0 ? (
            <Card className="col-span-full">
              <CardContent className="flex flex-col items-center justify-center py-12">
                <Activity className="mb-3 h-10 w-10 text-muted-foreground opacity-40" />
                <p className="text-muted-foreground">No strategies yet. Create one to get started.</p>
              </CardContent>
            </Card>
          ) : (
            strategies.map((s) => {
              const pnl = (s.parameters as Record<string, unknown>)?.["pnl"] as number | undefined;
              return (
                <Card
                  key={s.id}
                  className="cursor-pointer transition-colors hover:bg-muted/30"
                  onClick={() => navigate(`/strategies/${s.id}`)}
                >
                  <CardHeader className="flex flex-row items-start justify-between pb-2">
                    <div className="min-w-0">
                      <CardTitle className="truncate text-base">{s.name}</CardTitle>
                      <p className="text-xs text-muted-foreground capitalize">
                        {(s.type ?? s.strategy_type ?? "—").replace(/_/g, " ")}
                      </p>
                    </div>
                    <Switch
                      checked={s.enabled}
                      onClick={(e) => e.stopPropagation()}
                    />
                  </CardHeader>
                  <CardContent className="space-y-3">
                    <div className="flex flex-wrap gap-1">
                      {(s.symbols ?? []).slice(0, 3).map((sym) => (
                        <Badge key={sym} variant="secondary" className="text-[10px]">
                          {sym}
                        </Badge>
                      ))}
                      {(s.symbols ?? []).length > 3 && (
                        <Badge variant="secondary" className="text-[10px]">
                          +{s.symbols.length - 3}
                        </Badge>
                      )}
                    </div>
                    <div className="flex items-center justify-between">
                      {pnl != null ? (
                        <span className={cn(
                          "font-mono text-sm font-semibold tabular-nums",
                          pnl >= 0 ? "text-profit" : "text-loss",
                        )}>
                          {pnl >= 0 ? "+" : ""}₹{pnl.toFixed(0)}
                        </span>
                      ) : (
                        <span className="text-xs text-muted-foreground">No P&L data</span>
                      )}
                      <Badge variant={s.enabled ? "default" : "secondary"}>
                        {s.enabled ? "Active" : "Stopped"}
                      </Badge>
                    </div>
                    <div className="flex gap-1">
                      <Button
                        variant="ghost"
                        size="icon"
                        className="h-7 w-7"
                        onClick={(e) => {
                          e.stopPropagation();
                          navigate(`/strategies/${s.id}`);
                        }}
                      >
                        <Pencil className="h-3.5 w-3.5" />
                      </Button>
                      <Button
                        variant="ghost"
                        size="icon"
                        className="h-7 w-7 text-loss hover:text-loss"
                        onClick={(e) => {
                          e.stopPropagation();
                          if (window.confirm("Delete this strategy?")) {
                            deleteMutation.mutate(s.id);
                          }
                        }}
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                      </Button>
                    </div>
                  </CardContent>
                </Card>
              );
            })
          )}
        </div>
      ) : (
        /* Table View */
        <Card>
          <CardContent className="pt-4">
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Name</TableHead>
                  <TableHead>Type</TableHead>
                  <TableHead>Symbols</TableHead>
                  <TableHead>Status</TableHead>
                  <TableHead className="text-right">P&L</TableHead>
                  <TableHead className="w-24">Actions</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {strategies.length === 0 ? (
                  <TableRow>
                    <TableCell colSpan={6} className="py-8 text-center text-muted-foreground">
                      No strategies yet
                    </TableCell>
                  </TableRow>
                ) : strategies.map((s) => {
                  const pnl = (s.parameters as Record<string, unknown>)?.["pnl"] as number | undefined;
                  return (
                    <TableRow
                      key={s.id}
                      className="cursor-pointer"
                      onClick={() => navigate(`/strategies/${s.id}`)}
                    >
                      <TableCell className="font-medium text-primary">{s.name}</TableCell>
                      <TableCell className="capitalize text-sm">
                        {(s.type ?? s.strategy_type ?? "—").replace(/_/g, " ")}
                      </TableCell>
                      <TableCell className="text-sm">
                        {(s.symbols ?? []).slice(0, 3).join(", ")}
                        {(s.symbols ?? []).length > 3 ? "…" : ""}
                      </TableCell>
                      <TableCell>
                        <Badge variant={s.enabled ? "default" : "secondary"}>
                          {s.enabled ? "Active" : "Stopped"}
                        </Badge>
                      </TableCell>
                      <TableCell className="text-right">
                        {pnl != null ? (
                          <span className={cn("font-mono", pnl >= 0 ? "text-profit" : "text-loss")}>
                            {pnl >= 0 ? "+" : ""}₹{pnl.toFixed(0)}
                          </span>
                        ) : "—"}
                      </TableCell>
                      <TableCell>
                        <div className="flex gap-1" onClick={(e) => e.stopPropagation()}>
                          <Button variant="ghost" size="icon" className="h-7 w-7" onClick={() => navigate(`/strategies/${s.id}`)}>
                            <Pencil className="h-3.5 w-3.5" />
                          </Button>
                          <Button
                            variant="ghost"
                            size="icon"
                            className="h-7 w-7 text-loss hover:text-loss"
                            onClick={() => {
                              if (window.confirm("Delete this strategy?")) deleteMutation.mutate(s.id);
                            }}
                          >
                            <Trash2 className="h-3.5 w-3.5" />
                          </Button>
                        </div>
                      </TableCell>
                    </TableRow>
                  );
                })}
              </TableBody>
            </Table>
          </CardContent>
        </Card>
      )}

      <CreateStrategyModal
        open={createModalOpen}
        onClose={() => setCreateModalOpen(false)}
      />
    </div>
  );
}
