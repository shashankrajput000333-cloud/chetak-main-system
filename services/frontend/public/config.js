// Runtime configuration -- injected at deploy time, NOT at build time.
// In production, nginx serves this file with envsubst replacements.
// In development, these defaults are used as-is.
window.__ENV__ = {
  API_BASE_URL: "",           // Empty = relative /api/v1 (works with reverse proxy)
  WS_BASE_URL: "",            // Empty = derive from window.location
  ENVIRONMENT: "development",
};
