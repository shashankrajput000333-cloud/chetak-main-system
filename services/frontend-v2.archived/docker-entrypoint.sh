#!/bin/sh
# Runtime configuration injection via envsubst.
# Replaces ${API_BASE_URL}, ${WS_BASE_URL}, ${ENVIRONMENT} in config.js.template
# and writes the result to the served config.js.

TEMPLATE="/usr/share/nginx/html/config.js.template"
OUTPUT="/usr/share/nginx/html/config.js"

if [ -f "$TEMPLATE" ]; then
  envsubst '${API_BASE_URL} ${WS_BASE_URL} ${ENVIRONMENT} ${AI_CHAT_ENABLED} ${DISABLE_AUTH}' < "$TEMPLATE" > "$OUTPUT"
  echo "Runtime config injected: API_BASE_URL=${API_BASE_URL:-<empty>} ENVIRONMENT=${ENVIRONMENT:-development} DISABLE_AUTH=${DISABLE_AUTH:-false}"
fi

exec nginx -g "daemon off;"
