import api from "../client";
import {
  Broker,
  BrokerCredentials,
  BrokerSchema,
} from "../schemas";
import { z } from "zod";

export const brokersApi = {
  /**
   * List all configured brokers
   */
  async list(): Promise<Broker[]> {
    const response = await api.get<Broker[]>("/brokers/");
    return z.array(BrokerSchema).parse(response.data);
  },

  /**
   * Get a single broker by ID
   */
  async get(brokerId: string): Promise<Broker> {
    const response = await api.get<Broker>(`/brokers/${brokerId}`);
    return BrokerSchema.parse(response.data);
  },

  /**
   * Update broker credentials
   */
  async updateCredentials(
    brokerId: string,
    credentials: BrokerCredentials
  ): Promise<Broker> {
    const response = await api.put<Broker>(
      `/brokers/${brokerId}/credentials`,
      credentials
    );
    return BrokerSchema.parse(response.data);
  },

  /**
   * Enable a broker
   */
  async enable(brokerId: string): Promise<Broker> {
    const response = await api.post<Broker>(`/brokers/${brokerId}/enable`);
    return BrokerSchema.parse(response.data);
  },

  /**
   * Disable a broker
   */
  async disable(brokerId: string): Promise<Broker> {
    const response = await api.post<Broker>(`/brokers/${brokerId}/disable`);
    return BrokerSchema.parse(response.data);
  },

  /**
   * Test broker connection
   */
  async testConnection(brokerId: string): Promise<{
    success: boolean;
    message: string;
  }> {
    const response = await api.post<{ success: boolean; message: string }>(
      `/brokers/${brokerId}/test`
    );
    return response.data;
  },

  /**
   * Sync broker data (positions, orders, balance)
   */
  async sync(brokerId: string): Promise<{
    success: boolean;
    synced_at: string;
  }> {
    const response = await api.post<{ success: boolean; synced_at: string }>(
      `/brokers/${brokerId}/sync`
    );
    return response.data;
  },
};
