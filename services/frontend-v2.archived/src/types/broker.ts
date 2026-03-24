export interface BrokerInfo {
  name: string;
  display_name: string;
  connected: boolean;
  score: number;
  latency_ms: number;
  uptime_pct: number;
  fill_rate: number;
  last_connected: string | null;
}

export interface BrokerDetail extends BrokerInfo {
  auth_type: "totp" | "oauth" | "manual";
  features: string[];
  score_breakdown: {
    latency: number;
    reliability: number;
    fill_quality: number;
  };
  token_valid: boolean;
  token_expires_at: string | null;
}

export interface TokenStatus {
  valid: boolean;
  expires_at: string | null;
  broker: string;
}

export interface BrokerCredentials {
  api_key?: string;
  api_secret?: string;
  totp_secret?: string;
}

export interface BrokerTestResult {
  success: boolean;
  message: string;
  latency_ms?: number;
}
