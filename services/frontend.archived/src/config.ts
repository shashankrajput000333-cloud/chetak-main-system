/**
 * Runtime configuration -- reads from window.__ENV__ injected by config.js.
 * Falls back to sensible defaults for development.
 */

interface RuntimeEnv {
  API_BASE_URL: string;
  WS_BASE_URL: string;
  ENVIRONMENT: string;
  AI_CHAT_ENABLED: string;
  DISABLE_AUTH: string;
}

declare global {
  interface Window {
    __ENV__?: Partial<RuntimeEnv>;
  }
}

const env: RuntimeEnv = {
  API_BASE_URL: window.__ENV__?.API_BASE_URL || "",
  WS_BASE_URL: window.__ENV__?.WS_BASE_URL || "",
  ENVIRONMENT: window.__ENV__?.ENVIRONMENT || "development",
  AI_CHAT_ENABLED: window.__ENV__?.AI_CHAT_ENABLED || "true",
  DISABLE_AUTH: window.__ENV__?.DISABLE_AUTH || "false",
};

/** API base URL. Empty string means relative (works with reverse proxy). */
export const API_BASE_URL = env.API_BASE_URL
  ? `${env.API_BASE_URL}/api/v1`
  : "/api/v1";

/** WebSocket base URL. Derives from current location if not set. */
export function getWsUrl(): string {
  if (env.WS_BASE_URL) {
    return `${env.WS_BASE_URL}/ws`;
  }
  const protocol = window.location.protocol === "https:" ? "wss:" : "ws:";
  return `${protocol}//${window.location.host}/ws`;
}

export const IS_PRODUCTION = env.ENVIRONMENT === "production";

/** Whether AI chat feature is available (backend has API keys configured). */
export const AI_CHAT_ENABLED = env.AI_CHAT_ENABLED === "true";

/** Skip auth gates — set DISABLE_AUTH=true in Docker env or use dev mode. */
export const AUTH_DISABLED = env.DISABLE_AUTH === "true" || import.meta.env.DEV;
