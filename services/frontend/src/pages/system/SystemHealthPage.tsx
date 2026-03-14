import { useQuery } from "@tanstack/react-query";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Skeleton } from "@/components/ui/skeleton";
import { cn } from "@/lib/utils";
import api from "@/api/client";

interface ServiceStatus {
  name: string;
  codename: string;
  healthy: boolean;
  port: number;
}

interface SystemHealth {
  services: ServiceStatus[];
  kafka_lag: number;
  db_pool_active: number;
  db_pool_size: number;
  redis_connected: boolean;
  celery_workers: number;
}

const SERVICE_ORDER = ["vault", "pulse", "herald", "scout", "forge", "brain", "rider", "arena", "visor"];

export default function SystemHealthPage() {
  const { data: health, isLoading } = useQuery<SystemHealth>({
    queryKey: ["system-health"],
    queryFn: async () => (await api.get("/system/health")).data,
    staleTime: 15_000,
    refetchInterval: 15_000,
  });

  const services = health?.services ?? SERVICE_ORDER.map((name) => ({
    name,
    codename: name,
    healthy: false,
    port: 0,
  }));

  const healthyCount = services.filter((s) => s.healthy).length;

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-semibold">System Health</h1>
          <p className="text-sm text-muted-foreground">
            Infrastructure monitoring — {healthyCount}/{services.length} services healthy
          </p>
        </div>
        <Badge variant={healthyCount === services.length ? "default" : "destructive"}>
          {healthyCount === services.length ? "ALL HEALTHY" : `${services.length - healthyCount} DOWN`}
        </Badge>
      </div>

      {/* Container Status Grid */}
      <Card>
        <CardHeader className="pb-3">
          <CardTitle className="text-sm font-medium">Container Status</CardTitle>
        </CardHeader>
        <CardContent>
          {isLoading ? (
            <div className="grid grid-cols-3 gap-3 md:grid-cols-5">
              {Array.from({ length: 9 }).map((_, i) => (
                <Skeleton key={i} className="h-16" />
              ))}
            </div>
          ) : (
            <div className="grid grid-cols-3 gap-3 md:grid-cols-5">
              {services.map((svc) => (
                <div
                  key={svc.codename}
                  className={cn(
                    "flex flex-col items-center gap-1 rounded-lg border p-3",
                    svc.healthy ? "border-profit/20 bg-profit/5" : "border-loss/20 bg-loss/5",
                  )}
                >
                  <div className={cn(
                    "h-2.5 w-2.5 rounded-full",
                    svc.healthy ? "bg-emerald-500" : "bg-destructive",
                  )} />
                  <span className="text-xs font-medium">{svc.codename}</span>
                  {svc.port > 0 && (
                    <span className="text-[10px] text-muted-foreground">:{svc.port}</span>
                  )}
                </div>
              ))}
            </div>
          )}
        </CardContent>
      </Card>

      {/* Infrastructure Metrics */}
      <div className="grid gap-4 md:grid-cols-4">
        <Card>
          <CardContent className="p-4">
            <p className="text-xs text-muted-foreground">Kafka Lag</p>
            <p className="mt-1 font-mono-price text-lg font-semibold">
              {health?.kafka_lag ?? "—"}
            </p>
          </CardContent>
        </Card>
        <Card>
          <CardContent className="p-4">
            <p className="text-xs text-muted-foreground">DB Pool</p>
            <p className="mt-1 font-mono-price text-lg font-semibold">
              {health ? `${health.db_pool_active}/${health.db_pool_size}` : "—"}
            </p>
          </CardContent>
        </Card>
        <Card>
          <CardContent className="p-4">
            <p className="text-xs text-muted-foreground">Redis</p>
            <p className="mt-1 text-lg font-semibold">
              {health?.redis_connected ? (
                <Badge variant="default" className="text-xs">Connected</Badge>
              ) : (
                <Badge variant="destructive" className="text-xs">Disconnected</Badge>
              )}
            </p>
          </CardContent>
        </Card>
        <Card>
          <CardContent className="p-4">
            <p className="text-xs text-muted-foreground">Celery Workers</p>
            <p className="mt-1 font-mono-price text-lg font-semibold">
              {health?.celery_workers ?? "—"}
            </p>
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
