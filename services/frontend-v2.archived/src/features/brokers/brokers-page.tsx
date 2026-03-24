import { useQuery, useMutation } from "@tanstack/react-query";
import { toast } from "sonner";
import { Plug, PlugZap, TestTube, Loader2, ExternalLink } from "lucide-react";
import { brokersApi } from "@/api/endpoints/brokers";
import type { BrokerInfo, BrokerTestResult } from "@/types/broker";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { LoadingSkeleton } from "@/components/feedback/loading-skeleton";
import { EmptyState } from "@/components/feedback/empty-state";

function BrokerCard({ broker }: { broker: BrokerInfo }) {
  const { data: tokenStatus } = useQuery({
    queryKey: ["broker-token", broker.name],
    queryFn: () => brokersApi.getTokenStatus(broker.name).then((r) => r.data),
    refetchInterval: 60_000,
  });

  const testMutation = useMutation({
    mutationFn: () => brokersApi.test(broker.name).then((r) => r.data),
    onSuccess: (result: BrokerTestResult) => {
      if (result.success) {
        toast.success(`${broker.display_name}: ${result.message} (${result.latency_ms}ms)`);
      } else {
        toast.error(`${broker.display_name}: ${result.message}`);
      }
    },
    onError: () => { toast.error(`Failed to test ${broker.display_name}`); },
  });

  const authMutation = useMutation({
    mutationFn: () => brokersApi.getAuthUrl(broker.name).then((r) => r.data),
    onSuccess: (data) => {
      window.open(data.url, "_blank");
    },
    onError: () => { toast.error("Failed to get auth URL"); },
  });

  return (
    <Card className="border-[var(--color-border)] bg-[var(--color-surface-1)]">
      <CardHeader className="py-3">
        <CardTitle className="text-sm font-medium flex items-center justify-between">
          <span className="flex items-center gap-2">
            {broker.connected ? <PlugZap size={16} className="text-[var(--color-profit)]" /> : <Plug size={16} className="text-[var(--color-text-muted)]" />}
            {broker.display_name}
          </span>
          <Badge className={broker.connected ? "bg-[var(--color-profit)]/15 text-[var(--color-profit)]" : "bg-[var(--color-text-muted)]/15 text-[var(--color-text-muted)]"}>
            {broker.connected ? "Connected" : "Disconnected"}
          </Badge>
        </CardTitle>
      </CardHeader>
      <CardContent className="space-y-3">
        {tokenStatus && (
          <div className="text-xs text-[var(--color-text-secondary)]">
            Token: {tokenStatus.valid ? (
              <span className="text-[var(--color-profit)]">Valid</span>
            ) : (
              <span className="text-[var(--color-loss)]">Invalid/Expired</span>
            )}
            {tokenStatus.expires_at && <span className="ml-2 text-[var(--color-text-muted)]">Expires: {tokenStatus.expires_at}</span>}
          </div>
        )}
        <div className="flex gap-2">
          <Button size="sm" variant="outline" onClick={() => testMutation.mutate()} disabled={testMutation.isPending}>
            {testMutation.isPending ? <Loader2 size={14} className="animate-spin" /> : <TestTube size={14} />}
            Test
          </Button>
          {!broker.connected && (
            <Button size="sm" variant="outline" onClick={() => authMutation.mutate()} disabled={authMutation.isPending}>
              <ExternalLink size={14} /> Auth
            </Button>
          )}
        </div>
      </CardContent>
    </Card>
  );
}

export default function BrokersPage() {
  const { data: brokers, isLoading } = useQuery({
    queryKey: ["brokers"],
    queryFn: () => brokersApi.list().then((r) => r.data),
    refetchInterval: 30_000,
  });

  if (isLoading) return <LoadingSkeleton rows={6} />;

  return (
    <div className="p-4 space-y-4">
      <div className="flex items-center gap-2">
        <Plug size={20} className="text-[var(--color-primary)]" />
        <h1 className="text-lg font-semibold text-[var(--color-text-primary)]">Brokers</h1>
      </div>
      {!brokers || brokers.length === 0 ? (
        <EmptyState icon={<Plug size={32} />} title="No brokers configured" description="Configure broker credentials in the backend to connect." />
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
          {brokers.map((b) => <BrokerCard key={b.name} broker={b} />)}
        </div>
      )}
    </div>
  );
}
