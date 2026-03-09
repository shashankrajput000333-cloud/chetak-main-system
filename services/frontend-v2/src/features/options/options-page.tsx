import { useState } from "react";
import { useMutation } from "@tanstack/react-query";
import { LineChart, Line, XAxis, YAxis, Tooltip, ResponsiveContainer, ReferenceLine } from "recharts";
import { Grid3x3, Calculator, TrendingUp, Plus, Trash2, Play } from "lucide-react";
import { toast } from "sonner";
import { optionsApi } from "@/api/endpoints/options";
import type { GreeksRequest, PayoffLeg, PayoffRequest } from "@/types/options";
import { Tabs, TabsList, TabsTrigger, TabsContent } from "@/components/ui/tabs";
import { Card, CardHeader, CardTitle, CardContent } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Badge } from "@/components/ui/badge";
import { EmptyState } from "@/components/feedback/empty-state";
import { formatINR } from "@/lib/formatters";

function GreeksTab() {
  const [form, setForm] = useState<GreeksRequest>({
    symbol: "NSE:NIFTY50", strike: 22000, expiry: "", option_type: "CE", spot_price: 22000,
  });

  const mutation = useMutation({
    mutationFn: (data: GreeksRequest) => optionsApi.computeGreeks(data).then((r) => r.data),
    onError: () => { toast.error("Greeks computation failed"); },
  });

  const greeks = mutation.data;

  return (
    <div className="space-y-4 pt-4">
      <Card className="bg-[var(--color-surface-1)]">
        <CardHeader><CardTitle className="text-sm flex items-center gap-2"><Calculator size={16} />Greeks Calculator</CardTitle></CardHeader>
        <CardContent className="space-y-4">
          <div className="grid grid-cols-2 lg:grid-cols-5 gap-3">
            <div className="space-y-1"><Label className="text-xs">Symbol</Label><Input value={form.symbol} onChange={(e) => setForm({ ...form, symbol: e.target.value })} className="h-8 text-sm" /></div>
            <div className="space-y-1"><Label className="text-xs">Spot Price</Label><Input type="number" value={form.spot_price} onChange={(e) => setForm({ ...form, spot_price: Number(e.target.value) })} className="h-8 text-sm" /></div>
            <div className="space-y-1"><Label className="text-xs">Strike</Label><Input type="number" value={form.strike} onChange={(e) => setForm({ ...form, strike: Number(e.target.value) })} className="h-8 text-sm" /></div>
            <div className="space-y-1"><Label className="text-xs">Expiry</Label><Input type="date" value={form.expiry} onChange={(e) => setForm({ ...form, expiry: e.target.value })} className="h-8 text-sm" /></div>
            <div className="space-y-1"><Label className="text-xs">Type</Label>
              <div className="flex gap-1">
                <Button size="sm" variant={form.option_type === "CE" ? "default" : "outline"} onClick={() => setForm({ ...form, option_type: "CE" })} className="h-8 flex-1">CE</Button>
                <Button size="sm" variant={form.option_type === "PE" ? "default" : "outline"} onClick={() => setForm({ ...form, option_type: "PE" })} className="h-8 flex-1">PE</Button>
              </div>
            </div>
          </div>
          <Button onClick={() => mutation.mutate(form)} disabled={mutation.isPending}><Play size={16} />{mutation.isPending ? "Computing..." : "Compute Greeks"}</Button>
        </CardContent>
      </Card>

      {greeks && (
        <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
          <Card className="bg-[var(--color-surface-2)]"><CardContent className="pt-4 pb-4"><p className="text-[10px] text-[var(--color-text-muted)] uppercase">Delta</p><p className="text-lg font-mono font-semibold text-[var(--color-text-primary)]">{greeks.delta.toFixed(4)}</p></CardContent></Card>
          <Card className="bg-[var(--color-surface-2)]"><CardContent className="pt-4 pb-4"><p className="text-[10px] text-[var(--color-text-muted)] uppercase">Gamma</p><p className="text-lg font-mono font-semibold text-[var(--color-text-primary)]">{greeks.gamma.toFixed(6)}</p></CardContent></Card>
          <Card className="bg-[var(--color-surface-2)]"><CardContent className="pt-4 pb-4"><p className="text-[10px] text-[var(--color-text-muted)] uppercase">Theta</p><p className="text-lg font-mono font-semibold text-[var(--color-loss)]">{greeks.theta.toFixed(4)}</p></CardContent></Card>
          <Card className="bg-[var(--color-surface-2)]"><CardContent className="pt-4 pb-4"><p className="text-[10px] text-[var(--color-text-muted)] uppercase">Vega</p><p className="text-lg font-mono font-semibold text-[var(--color-text-primary)]">{greeks.vega.toFixed(4)}</p></CardContent></Card>
          <Card className="bg-[var(--color-surface-2)]"><CardContent className="pt-4 pb-4"><p className="text-[10px] text-[var(--color-text-muted)] uppercase">IV</p><p className="text-lg font-mono font-semibold text-[var(--color-info)]">{(greeks.iv * 100).toFixed(2)}%</p></CardContent></Card>
          <Card className="bg-[var(--color-surface-2)]"><CardContent className="pt-4 pb-4"><p className="text-[10px] text-[var(--color-text-muted)] uppercase">Premium</p><p className="text-lg font-mono font-semibold text-[var(--color-primary)]">{formatINR(greeks.premium)}</p></CardContent></Card>
          <Card className="bg-[var(--color-surface-2)]"><CardContent className="pt-4 pb-4"><p className="text-[10px] text-[var(--color-text-muted)] uppercase">Rho</p><p className="text-lg font-mono font-semibold text-[var(--color-text-primary)]">{greeks.rho.toFixed(4)}</p></CardContent></Card>
        </div>
      )}
    </div>
  );
}

function PayoffTab() {
  const [legs, setLegs] = useState<PayoffLeg[]>([]);
  const [spotPrice, setSpotPrice] = useState("22000");

  const mutation = useMutation({
    mutationFn: (data: PayoffRequest) => optionsApi.computePayoff(data).then((r) => r.data),
    onError: () => { toast.error("Payoff computation failed"); },
  });

  const result = mutation.data;

  function addLeg() {
    setLegs([...legs, { strike: 22000, option_type: "CE", side: "BUY", quantity: 1, premium: 100 }]);
  }

  function removeLeg(index: number) {
    setLegs(legs.filter((_, i) => i !== index));
  }

  function updateLeg(index: number, updates: Partial<PayoffLeg>) {
    setLegs(legs.map((leg, i) => i === index ? { ...leg, ...updates } : leg));
  }

  function handleCompute() {
    if (legs.length === 0) { toast.error("Add at least one leg"); return; }
    mutation.mutate({ legs, spot_price: Number(spotPrice) });
  }

  return (
    <div className="space-y-4 pt-4">
      <Card className="bg-[var(--color-surface-1)]">
        <CardHeader><CardTitle className="text-sm flex items-center gap-2"><TrendingUp size={16} />Payoff Diagram</CardTitle></CardHeader>
        <CardContent className="space-y-4">
          <div className="space-y-1 max-w-xs"><Label className="text-xs">Spot Price</Label><Input type="number" value={spotPrice} onChange={(e) => setSpotPrice(e.target.value)} className="h-8 text-sm" /></div>

          {legs.map((leg, i) => (
            <div key={i} className="flex items-end gap-2 rounded-md bg-[var(--color-surface-2)] p-2">
              <div className="space-y-1 flex-1"><Label className="text-[10px]">Strike</Label><Input type="number" value={leg.strike} onChange={(e) => updateLeg(i, { strike: Number(e.target.value) })} className="h-7 text-xs" /></div>
              <div className="space-y-1"><Label className="text-[10px]">Type</Label><div className="flex gap-0.5"><Button size="sm" variant={leg.option_type === "CE" ? "default" : "outline"} onClick={() => updateLeg(i, { option_type: "CE" })} className="h-7 text-[10px] px-2">CE</Button><Button size="sm" variant={leg.option_type === "PE" ? "default" : "outline"} onClick={() => updateLeg(i, { option_type: "PE" })} className="h-7 text-[10px] px-2">PE</Button></div></div>
              <div className="space-y-1"><Label className="text-[10px]">Side</Label><div className="flex gap-0.5"><Button size="sm" variant={leg.side === "BUY" ? "default" : "outline"} onClick={() => updateLeg(i, { side: "BUY" })} className="h-7 text-[10px] px-2">Buy</Button><Button size="sm" variant={leg.side === "SELL" ? "default" : "outline"} onClick={() => updateLeg(i, { side: "SELL" })} className="h-7 text-[10px] px-2">Sell</Button></div></div>
              <div className="space-y-1 w-16"><Label className="text-[10px]">Qty</Label><Input type="number" value={leg.quantity} onChange={(e) => updateLeg(i, { quantity: Number(e.target.value) })} className="h-7 text-xs" /></div>
              <div className="space-y-1 w-20"><Label className="text-[10px]">Premium</Label><Input type="number" value={leg.premium} onChange={(e) => updateLeg(i, { premium: Number(e.target.value) })} className="h-7 text-xs" /></div>
              <Button size="sm" variant="ghost" onClick={() => removeLeg(i)} className="h-7 px-1"><Trash2 size={14} className="text-[var(--color-loss)]" /></Button>
            </div>
          ))}

          <div className="flex gap-2">
            <Button size="sm" variant="outline" onClick={addLeg}><Plus size={14} /> Add Leg</Button>
            <Button size="sm" onClick={handleCompute} disabled={mutation.isPending || legs.length === 0}><Play size={14} />{mutation.isPending ? "Computing..." : "Compute Payoff"}</Button>
          </div>
        </CardContent>
      </Card>

      {result && (
        <div className="space-y-3">
          <div className="grid grid-cols-3 gap-3">
            <Card className="bg-[var(--color-surface-2)]"><CardContent className="pt-4 pb-4"><p className="text-[10px] text-[var(--color-text-muted)] uppercase">Max Profit</p><p className="text-sm font-mono text-[var(--color-profit)]">{result.max_profit !== null ? formatINR(result.max_profit) : "Unlimited"}</p></CardContent></Card>
            <Card className="bg-[var(--color-surface-2)]"><CardContent className="pt-4 pb-4"><p className="text-[10px] text-[var(--color-text-muted)] uppercase">Max Loss</p><p className="text-sm font-mono text-[var(--color-loss)]">{result.max_loss !== null ? formatINR(result.max_loss) : "Unlimited"}</p></CardContent></Card>
            <Card className="bg-[var(--color-surface-2)]"><CardContent className="pt-4 pb-4"><p className="text-[10px] text-[var(--color-text-muted)] uppercase">Breakeven</p><div className="flex gap-1">{result.breakeven.map((bp: number, i: number) => <Badge key={i} variant="outline" className="text-[10px] font-mono">{bp.toFixed(0)}</Badge>)}</div></CardContent></Card>
          </div>
          <Card className="bg-[var(--color-surface-1)]">
            <CardContent className="pt-4">
              <div className="h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={result.prices.map((price: number, i: number) => ({ price, pnl: result.payoff[i] }))}>
                    <XAxis dataKey="price" tick={{ fontSize: 10, fill: "var(--color-text-muted)" }} axisLine={false} tickLine={false} />
                    <YAxis tickFormatter={(v: number) => formatINR(v)} tick={{ fontSize: 10, fill: "var(--color-text-muted)" }} axisLine={false} tickLine={false} width={60} />
                    <Tooltip contentStyle={{ background: "var(--color-surface-2)", border: "1px solid var(--color-border)", borderRadius: "6px", fontSize: 12 }} formatter={(v: number) => [formatINR(v), "PnL"]} />
                    <ReferenceLine y={0} stroke="var(--color-text-muted)" strokeDasharray="3 3" />
                    <Line type="monotone" dataKey="pnl" stroke="var(--color-primary)" strokeWidth={2} dot={false} />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            </CardContent>
          </Card>
        </div>
      )}

      {!result && legs.length === 0 && (
        <EmptyState icon={<TrendingUp size={32} />} title="Build a strategy" description="Add option legs and compute the payoff diagram." />
      )}
    </div>
  );
}

export default function OptionsPage() {
  return (
    <div className="p-4 space-y-4">
      <div className="flex items-center gap-2">
        <Grid3x3 size={20} className="text-[var(--color-primary)]" />
        <h1 className="text-lg font-semibold text-[var(--color-text-primary)]">Options</h1>
      </div>
      <Tabs defaultValue="greeks">
        <TabsList>
          <TabsTrigger value="greeks">Greeks Calculator</TabsTrigger>
          <TabsTrigger value="payoff">Payoff Diagram</TabsTrigger>
        </TabsList>
        <TabsContent value="greeks"><GreeksTab /></TabsContent>
        <TabsContent value="payoff"><PayoffTab /></TabsContent>
      </Tabs>
    </div>
  );
}
