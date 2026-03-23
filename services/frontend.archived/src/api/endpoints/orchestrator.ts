import api from "../client";
import {
  OrchestratorStatus,
  OrchestratorCommand,
  OrchestratorStatusSchema,
} from "../schemas";

export const orchestratorApi = {
  /**
   * Get orchestrator status
   */
  async getStatus(): Promise<OrchestratorStatus> {
    const response = await api.get<OrchestratorStatus>("/orchestrator/status");
    return OrchestratorStatusSchema.parse(response.data);
  },

  /**
   * Send a command to the orchestrator
   */
  async sendCommand(command: OrchestratorCommand): Promise<{
    success: boolean;
    message: string;
  }> {
    const response = await api.post<{ success: boolean; message: string }>(
      "/orchestrator/command",
      command
    );
    return response.data;
  },

  /**
   * Start the orchestrator
   */
  async start(strategyId?: string): Promise<{ success: boolean; message: string }> {
    return this.sendCommand({
      command: "start",
      strategy_id: strategyId,
    });
  },

  /**
   * Stop the orchestrator
   */
  async stop(strategyId?: string): Promise<{ success: boolean; message: string }> {
    return this.sendCommand({
      command: "stop",
      strategy_id: strategyId,
    });
  },

  /**
   * Pause the orchestrator
   */
  async pause(strategyId?: string): Promise<{ success: boolean; message: string }> {
    return this.sendCommand({
      command: "pause",
      strategy_id: strategyId,
    });
  },

  /**
   * Resume the orchestrator
   */
  async resume(strategyId?: string): Promise<{ success: boolean; message: string }> {
    return this.sendCommand({
      command: "resume",
      strategy_id: strategyId,
    });
  },

  /**
   * Get orchestrator logs
   */
  async getLogs(params?: {
    level?: string;
    limit?: number;
    since?: string;
  }): Promise<Array<{
    timestamp: string;
    level: string;
    message: string;
    context?: Record<string, unknown>;
  }>> {
    const response = await api.get("/orchestrator/logs", { params });
    return response.data;
  },

  /**
   * Get orchestrator metrics
   */
  async getMetrics(): Promise<{
    uptime_seconds: number;
    active_strategies: number;
    total_orders_today: number;
    total_pnl_today_paisa: number;
    cpu_percent: number;
    memory_mb: number;
  }> {
    const response = await api.get("/orchestrator/metrics");
    return response.data;
  },
};
