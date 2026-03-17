import api from "../client";
import {
  OrderRequest,
  OrderResponse,
  Order,
  Position,
  OrderResponseSchema,
  OrderSchema,
  PositionSchema,
} from "../schemas";
import { z } from "zod";

export interface OrderDecisionContext {
  order_id: string;
  signal_type: string;
  signal_confidence: number;
  regime: string;
  ml_penalty: number;
  regime_penalty: number;
  correlation_penalty: number;
  combined_penalty: number;
  sizing_method: string;
  timestamp: string;
}

export const tradingApi = {
  /**
   * Place a new order
   * Requires X-Trading-PIN header to be set
   */
  async placeOrder(
    order: OrderRequest,
    tradingPin: string
  ): Promise<OrderResponse> {
    const response = await api.post<OrderResponse>("/trading/orders", order, {
      headers: {
        "X-Trading-PIN": tradingPin,
      },
    });
    return OrderResponseSchema.parse(response.data);
  },

  /**
   * List all orders with optional filters
   */
  async listOrders(params?: {
    symbol?: string;
    status?: string;
  }): Promise<Order[]> {
    const response = await api.get<Order[]>("/trading/orders", { params });
    return z.array(OrderSchema).parse(response.data);
  },

  /**
   * Get a single order by ID
   */
  async getOrder(orderId: string): Promise<Order> {
    const response = await api.get<Order>(`/trading/orders/${orderId}`);
    return OrderSchema.parse(response.data);
  },

  /**
   * Cancel an order
   * Requires X-Trading-PIN header to be set
   */
  async cancelOrder(
    orderId: string,
    tradingPin: string
  ): Promise<OrderResponse> {
    const response = await api.delete<OrderResponse>(
      `/trading/orders/${orderId}`,
      {
        headers: {
          "X-Trading-PIN": tradingPin,
        },
      }
    );
    return OrderResponseSchema.parse(response.data);
  },

  /**
   * List all positions
   */
  async listPositions(): Promise<Position[]> {
    const response = await api.get<Position[]>("/trading/positions");
    return z.array(PositionSchema).parse(response.data);
  },

  /**
   * Get position for a specific symbol
   */
  async getPosition(symbol: string): Promise<Position | null> {
    try {
      const response = await api.get<Position>(`/trading/positions/${symbol}`);
      return PositionSchema.parse(response.data);
    } catch (error: any) {
      if (error?.response?.status === 404) {
        return null;
      }
      throw error;
    }
  },

  /**
   * Close a position (market sell for long, market buy for short)
   * Requires X-Trading-PIN header to be set
   */
  async closePosition(
    symbol: string,
    tradingPin: string
  ): Promise<OrderResponse> {
    const response = await api.post<OrderResponse>(
      `/trading/positions/${symbol}/close`,
      {},
      {
        headers: {
          "X-Trading-PIN": tradingPin,
        },
      }
    );
    return OrderResponseSchema.parse(response.data);
  },

  /**
   * Get decision context for an order (signal, regime, penalties, sizing)
   */
  async getOrderDecision(orderId: string) {
    const response = await api.get<OrderDecisionContext>(
      `/trading/orders/${orderId}/decision`,
    );
    return response.data;
  },
};
