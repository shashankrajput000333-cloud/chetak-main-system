import { z } from 'zod';
import api from '../client';

// ---------------------------------------------------------------------------
// Schemas
// ---------------------------------------------------------------------------

const AdvancedOrderResponseSchema = z.object({
  order_id: z.string(),
  order_type: z.string(),
  status: z.string(),
  legs: z.array(z.record(z.string(), z.unknown())),
  message: z.string().default(''),
});
export type AdvancedOrderResponse = z.infer<typeof AdvancedOrderResponseSchema>;

export interface BracketOrderRequest {
  symbol: string;
  side: string;
  qty: number;
  entry_price: number;
  stop_loss: number;
  target: number;
}

export interface CoverOrderRequest {
  symbol: string;
  side: string;
  qty: number;
  price: number;
  stop_loss: number;
}

export interface GTTOrderRequest {
  symbol: string;
  side: string;
  qty: number;
  trigger_price: number;
  limit_price?: number;
}

export interface IcebergOrderRequest {
  symbol: string;
  side: string;
  qty: number;
  price: number;
  chunk_size?: number;
}

export interface TWAPOrderRequest {
  symbol: string;
  side: string;
  qty: number;
  price: number;
  duration_sec?: number;
  num_slices?: number;
}

// ---------------------------------------------------------------------------
// API
// ---------------------------------------------------------------------------

export const advancedOrdersApi = {
  async placeBracket(params: BracketOrderRequest, pin: string): Promise<AdvancedOrderResponse> {
    const { data } = await api.post('/advanced-orders/bracket', params, {
      headers: { 'X-Trading-PIN': pin },
    });
    return AdvancedOrderResponseSchema.parse(data);
  },

  async placeCover(params: CoverOrderRequest, pin: string): Promise<AdvancedOrderResponse> {
    const { data } = await api.post('/advanced-orders/cover', params, {
      headers: { 'X-Trading-PIN': pin },
    });
    return AdvancedOrderResponseSchema.parse(data);
  },

  async placeGTT(params: GTTOrderRequest, pin: string): Promise<AdvancedOrderResponse> {
    const { data } = await api.post('/advanced-orders/gtt', params, {
      headers: { 'X-Trading-PIN': pin },
    });
    return AdvancedOrderResponseSchema.parse(data);
  },

  async placeIceberg(params: IcebergOrderRequest, pin: string): Promise<AdvancedOrderResponse> {
    const { data } = await api.post('/advanced-orders/iceberg', params, {
      headers: { 'X-Trading-PIN': pin },
    });
    return AdvancedOrderResponseSchema.parse(data);
  },

  async placeTWAP(params: TWAPOrderRequest, pin: string): Promise<AdvancedOrderResponse> {
    const { data } = await api.post('/advanced-orders/twap', params, {
      headers: { 'X-Trading-PIN': pin },
    });
    return AdvancedOrderResponseSchema.parse(data);
  },

  async getOrder(orderId: string): Promise<AdvancedOrderResponse> {
    const { data } = await api.get(`/advanced-orders/${orderId}`);
    return AdvancedOrderResponseSchema.parse(data);
  },
};
