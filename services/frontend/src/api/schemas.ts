import { z } from "zod";

// Auth schemas
export const LoginRequestSchema = z.object({
  username: z.string().min(1),
  password: z.string().min(1),
});

export const RegisterRequestSchema = z.object({
  username: z.string().min(3),
  email: z.string().email(),
  password: z.string().min(8),
});

export const AuthResponseSchema = z.object({
  access_token: z.string(),
  token_type: z.string().default("bearer"),
  expires_in: z.number().optional(),
});

export const RefreshResponseSchema = z.object({
  access_token: z.string(),
});

// User schema
export const UserSchema = z.object({
  username: z.string(),
  email: z.string().email().optional(),
  role: z.enum(["admin", "trader", "viewer"] as const),
});

// Strategy schemas
export const StrategyConfigSchema = z.object({
  strategy_id: z.string(),
  name: z.string(),
  strategy_type: z.string(),
  symbols: z.array(z.string()),
  enabled: z.boolean().default(true),
  parameters: z.record(z.string(), z.unknown()).optional(),
  risk_limits: z
    .object({
      max_position_size: z.number().optional(),
      max_daily_loss: z.number().optional(),
      max_drawdown: z.number().optional(),
    })
    .optional(),
  created_at: z.string().optional(),
  updated_at: z.string().optional(),
});

export const CreateStrategyRequestSchema = z.object({
  name: z.string().min(1),
  strategy_type: z.string(),
  symbols: z.array(z.string()).min(1),
  parameters: z.record(z.string(), z.unknown()).optional(),
  risk_limits: z
    .object({
      max_position_size: z.number().optional(),
      max_daily_loss: z.number().optional(),
      max_drawdown: z.number().optional(),
    })
    .optional(),
});

export const UpdateStrategyRequestSchema = CreateStrategyRequestSchema.partial();

// Trading schemas
export const OrderRequestSchema = z.object({
  symbol: z.string(),
  side: z.enum(["buy", "sell"] as const),
  quantity: z.number().positive(),
  price: z.number().positive().optional(),
  price_paisa: z.number().int().positive().optional(),
  order_type: z.enum(["MARKET", "LIMIT"] as const).default("MARKET"),
});

export const OrderResponseSchema = z.object({
  order_id: z.string(),
  status: z.string(),
  message: z.string().optional(),
});

export const OrderSchema = z.object({
  order_id: z.string(),
  symbol: z.string(),
  side: z.enum(["buy", "sell"] as const),
  quantity: z.number(),
  price_paisa: z.number().optional(),
  order_type: z.string(),
  status: z.enum(["pending", "submitted", "filled", "cancelled", "rejected"] as const),
  filled_quantity: z.number().optional(),
  filled_price_paisa: z.number().optional(),
  created_at: z.string(),
  updated_at: z.string().optional(),
});

export const PositionSchema = z.object({
  symbol: z.string(),
  quantity: z.number(),
  avg_price_paisa: z.number(),
  current_price_paisa: z.number().optional(),
  pnl_paisa: z.number().optional(),
  pnl_percent: z.number().optional(),
  unrealized_pnl_paisa: z.number().optional(),
});

// Broker schemas
export const BrokerSchema = z.object({
  broker_id: z.string(),
  name: z.string(),
  enabled: z.boolean(),
  connected: z.boolean().optional(),
  credentials_set: z.boolean().optional(),
  last_sync: z.string().optional(),
});

export const BrokerCredentialsSchema = z.object({
  api_key: z.string(),
  api_secret: z.string(),
  client_id: z.string().optional(),
  additional_fields: z.record(z.string(), z.string()).optional(),
});

// Orchestrator schemas
export const OrchestratorStatusSchema = z.object({
  status: z.enum(["running", "paused", "stopped"] as const),
  active_strategies: z.number(),
  total_positions: z.number(),
  daily_pnl_paisa: z.number().optional(),
  uptime_seconds: z.number().optional(),
});

export const OrchestratorCommandSchema = z.object({
  command: z.enum(["start", "stop", "pause", "resume"] as const),
  strategy_id: z.string().optional(),
});

// Market data schemas
export const TickDataSchema = z.object({
  symbol: z.string(),
  ltp_paisa: z.number(),
  bid_paisa: z.number().optional(),
  ask_paisa: z.number().optional(),
  volume: z.number().optional(),
  timestamp_ms: z.number(),
});

export const CandleDataSchema = z.object({
  symbol: z.string(),
  timeframe: z.string(),
  open_paisa: z.number(),
  high_paisa: z.number(),
  low_paisa: z.number(),
  close_paisa: z.number(),
  volume: z.number(),
  timestamp_ms: z.number(),
});

// Type exports (inferred from schemas)
export type LoginRequest = z.infer<typeof LoginRequestSchema>;
export type RegisterRequest = z.infer<typeof RegisterRequestSchema>;
export type AuthResponse = z.infer<typeof AuthResponseSchema>;
export type RefreshResponse = z.infer<typeof RefreshResponseSchema>;
export type User = z.infer<typeof UserSchema>;

export type StrategyConfig = z.infer<typeof StrategyConfigSchema>;
export type CreateStrategyRequest = z.infer<typeof CreateStrategyRequestSchema>;
export type UpdateStrategyRequest = z.infer<typeof UpdateStrategyRequestSchema>;

export type OrderRequest = z.infer<typeof OrderRequestSchema>;
export type OrderResponse = z.infer<typeof OrderResponseSchema>;
export type Order = z.infer<typeof OrderSchema>;
export type Position = z.infer<typeof PositionSchema>;

export type Broker = z.infer<typeof BrokerSchema>;
export type BrokerCredentials = z.infer<typeof BrokerCredentialsSchema>;

export type OrchestratorStatus = z.infer<typeof OrchestratorStatusSchema>;
export type OrchestratorCommand = z.infer<typeof OrchestratorCommandSchema>;

export type TickData = z.infer<typeof TickDataSchema>;
export type CandleData = z.infer<typeof CandleDataSchema>;
