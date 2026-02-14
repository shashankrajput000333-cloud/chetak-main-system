import api from "../client";
import {
  StrategyConfig,
  CreateStrategyRequest,
  UpdateStrategyRequest,
  StrategyConfigSchema,
} from "../schemas";
import { z } from "zod";

export const strategiesApi = {
  /**
   * List all strategies
   */
  async list(): Promise<StrategyConfig[]> {
    const response = await api.get<StrategyConfig[]>("/strategies/");
    return z.array(StrategyConfigSchema).parse(response.data);
  },

  /**
   * Get a single strategy by ID
   */
  async get(strategyId: string): Promise<StrategyConfig> {
    const response = await api.get<StrategyConfig>(`/strategies/${strategyId}`);
    return StrategyConfigSchema.parse(response.data);
  },

  /**
   * Create a new strategy
   */
  async create(data: CreateStrategyRequest): Promise<StrategyConfig> {
    const response = await api.post<StrategyConfig>("/strategies/", data);
    return StrategyConfigSchema.parse(response.data);
  },

  /**
   * Update an existing strategy
   */
  async update(
    strategyId: string,
    data: UpdateStrategyRequest
  ): Promise<StrategyConfig> {
    const response = await api.patch<StrategyConfig>(
      `/strategies/${strategyId}`,
      data
    );
    return StrategyConfigSchema.parse(response.data);
  },

  /**
   * Delete a strategy
   */
  async delete(strategyId: string): Promise<void> {
    await api.delete(`/strategies/${strategyId}`);
  },

  /**
   * Enable a strategy
   */
  async enable(strategyId: string): Promise<StrategyConfig> {
    const response = await api.post<StrategyConfig>(
      `/strategies/${strategyId}/enable`
    );
    return StrategyConfigSchema.parse(response.data);
  },

  /**
   * Disable a strategy
   */
  async disable(strategyId: string): Promise<StrategyConfig> {
    const response = await api.post<StrategyConfig>(
      `/strategies/${strategyId}/disable`
    );
    return StrategyConfigSchema.parse(response.data);
  },

  /**
   * Get strategy performance metrics
   */
  async getMetrics(strategyId: string): Promise<{
    total_pnl_paisa: number;
    win_rate: number;
    total_trades: number;
    active_positions: number;
  }> {
    const response = await api.get(`/strategies/${strategyId}/metrics`);
    return response.data;
  },
};
