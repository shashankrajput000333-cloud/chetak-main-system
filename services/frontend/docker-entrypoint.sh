#!/bin/sh
# Runtime environment injection for visor container.
#
# Writes window.__ENV__ into config.js from Docker env vars.
# This allows API_BASE_URL, WS_BASE_URL, etc. to be set at
# container start time rather than at build time.

CONFIG_FILE="/usr/share/nginx/html/config.js"

cat > "$CONFIG_FILE" <<EOF
window.__ENV__ = {
  API_BASE_URL: "${API_BASE_URL:-}",
  WS_BASE_URL: "${WS_BASE_URL:-}",
  ENVIRONMENT: "${ENVIRONMENT:-production}",
  AI_CHAT_ENABLED: "${AI_CHAT_ENABLED:-true}",
  DISABLE_AUTH: "${DISABLE_AUTH:-false}"
};
EOF

echo "[visor] Runtime config injected into $CONFIG_FILE"

exec "$@"
