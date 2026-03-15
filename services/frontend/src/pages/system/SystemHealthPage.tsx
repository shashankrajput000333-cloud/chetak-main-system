import { useQuery } from "@tanstack/react-query";
import { motion } from "motion/react";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Skeleton } from "@/components/ui/skeleton";
import { CardSpotlight } from "@/components/ui/card-spotlight";
import { TextGenerateEffect } from "@/components/ui/text-generate-effect";
import { cn } from "@/lib/utils";
import api from "@/api/client";

/* -------------------------------------------------------------------------- */
/*  Types matching backend SystemHealthResponse                               */
/* -------------------------------------------------------------------------- */

interface ContainerStatus {
  name: string;
  codename: string;
  status: string;
  port: number | null;
}

interface SystemHealthResponse {
  containers: ContainerStatus[];
  celery: { workers: number; active_tasks: number; queued_tasks: number };
  kafka: { connected: boolean; consumer_lag: number };
  database: { connected: boolean; pool_size: number; pool_free: number };
  redis: { connected: boolean; used_memory_mb: number };
  overall: string;
}

const FALLBACK_CONTAINERS: ContainerStatus[] = [
  { name: "vault", codename: "vault", status: "unknown", port: 5432 },
  { name: "pulse", codename: "pulse", status: "unknown", port: 6379 },
  { name: "herald", codename: "herald", status: "unknown", port: 9092 },
  { name: "scout", codename: "scout", status: "unknown", port: 8001 },
  { name: "forge", codename: "forge", status: "unknown", port: 8000 },
  { name: "brain", codename: "brain", status: "unknown", port: 8002 },
  { name: "rider", codename: "rider", status: "unknown", port: 9100 },
  { name: "arena", codename: "arena", status: "unknown", port: 8003 },
  { name: "visor", codename: "visor", status: "unknown", port: 3000 },
];

/* -------------------------------------------------------------------------- */
/*  Page                                                                      */
/* -------------------------------------------------------------------------- */

export default function SystemHealthPage() {
  const { data: health, isLoading } = useQuery<SystemHealthResponse>({
    queryKey: ["system-health"],
    queryFn: async () => (await api.get("/system/health")).data,
    staleTime: 15_000,
    refetchInterval: 15_000,
  });

  const containers = health?.containers ?? FALLBACK_CONTAINERS;
  const healthyCount = containers.filter((c) => c.status === "healthy").length;
  const totalCount = containers.length;
  const allHealthy = healthyCount === totalCount && totalCount > 0;

  const dbConnected = health?.database?.connected ?? false;
  const dbPoolSize = health?.database?.pool_size ?? 0;
  const dbPoolFree = health?.database?.pool_free ?? 0;
  const dbActive = dbPoolSize - dbPoolFree;

  const redisConnected = health?.redis?.connected ?? false;
  const redisMemMb = health?.redis?.used_memory_mb ?? 0;

  const kafkaConnected = health?.kafka?.connected ?? false;
  const kafkaLag = health?.kafka?.consumer_lag ?? 0;

  const celeryWorkers = health?.celery?.workers ?? 0;

  const statusText = allHealthy
    ? "ALL SYSTEMS HEALTHY"
    : `${totalCount - healthyCount} SERVICES DOWN`;

  return (
    <div className="space-y-4">
      {/* Header */}
      <div className="flex items-center justify-between">
        <div>
          <TextGenerateEffect
            words="System Health"
            className="text-2xl font-semibold"
            as="h1"
            delay={70}
          />
          <p className="text-sm text-muted-foreground mt-1">
            Infrastructure Monitoring
          </p>
        </div>
        <div className="flex items-center gap-3">
          <TextGenerateEffect
            words={statusText}
            className={cn(
              "text-sm font-bold tracking-wide",
              allHealthy ? "text-profit" : "text-loss",
            )}
            as="span"
            delay={50}
          />
          <Badge
            variant={allHealthy ? "default" : "destructive"}
            className="text-sm px-3 py-1"
          >
            {allHealthy
              ? `${healthyCount}/${totalCount} HEALTHY`
              : `${totalCount - healthyCount} DOWN`}
          </Badge>
        </div>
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
              {containers.map((svc, i) => {
                const isHealthy = svc.status === "healthy";
                return (
                  <motion.div
                    key={svc.codename}
                    initial={{ opacity: 0, scale: 0.95 }}
                    animate={{ opacity: 1, scale: 1 }}
                    transition={{ duration: 0.2, delay: i * 0.04 }}
                  >
                    <CardSpotlight
                      className={cn(
                        "flex flex-col items-center gap-1 p-3",
                        isHealthy
                          ? "border-profit/20 bg-profit/5"
                          : "border-loss/20 bg-loss/5",
                      )}
                    >
                      <div
                        className={cn(
                          "h-2.5 w-2.5 rounded-full",
                          isHealthy ? "bg-emerald-500 status-dot-pulse" : "bg-destructive animate-pulse",
                        )}
                      />
                      <span className="text-xs font-medium">{svc.codename}</span>
                      {svc.port != null && svc.port > 0 && (
                        <span className="text-[10px] text-muted-foreground">
                          :{svc.port}
                        </span>
                      )}
                    </CardSpotlight>
                  </motion.div>
                );
              })}
            </div>
          )}
        </CardContent>
      </Card>

      {/* Infrastructure Metrics */}
      <div className="grid gap-4 md:grid-cols-4">
        {/* Kafka */}
        <CardSpotlight>
          <div className="p-4">
            <p className="text-xs text-muted-foreground">Kafka Lag</p>
            <p className="mt-1 font-mono-price text-lg font-semibold">
              {health ? kafkaLag : "\u2014"}
            </p>
            <Badge
              variant="outline"
              className={cn(
                "mt-1 text-[10px]",
                kafkaConnected
                  ? "text-profit border-profit/50"
                  : "text-muted-foreground",
              )}
            >
              {kafkaConnected ? "connected" : "unknown"}
            </Badge>
          </div>
        </CardSpotlight>

        {/* DB Pool */}
        <CardSpotlight>
          <div className="p-4">
            <p className="text-xs text-muted-foreground">DB Pool</p>
            <p className="mt-1 font-mono-price text-lg font-semibold">
              {health ? `${dbActive}/${dbPoolSize} active` : "\u2014"}
            </p>
            <Badge
              variant="outline"
              className={cn(
                "mt-1 text-[10px]",
                dbConnected
                  ? "text-profit border-profit/50"
                  : "text-muted-foreground",
              )}
            >
              {dbConnected ? "connected" : "disconnected"}
            </Badge>
          </div>
        </CardSpotlight>

        {/* Redis */}
        <CardSpotlight>
          <div className="p-4">
            <p className="text-xs text-muted-foreground">Redis</p>
            <p className="mt-1 font-mono-price text-lg font-semibold">
              {health ? `${redisMemMb.toFixed(1)} MB` : "\u2014"}
            </p>
            <Badge
              variant="outline"
              className={cn(
                "mt-1 text-[10px]",
                redisConnected
                  ? "text-profit border-profit/50"
                  : "text-loss border-loss/50",
              )}
            >
              {redisConnected ? "connected" : "disconnected"}
            </Badge>
          </div>
        </CardSpotlight>

        {/* Celery Workers */}
        <CardSpotlight>
          <div className="p-4">
            <p className="text-xs text-muted-foreground">Celery Workers</p>
            <p className="mt-1 font-mono-price text-lg font-semibold">
              {health ? `${celeryWorkers} workers` : "\u2014"}
            </p>
          </div>
        </CardSpotlight>
      </div>
    </div>
  );
}
