#!/bin/sh
# Runtime configuration injection via envsubst.
# Replaces ${API_BASE_URL}, ${WS_BASE_URL}, ${ENVIRONMENT} in config.js.template
# and writes the result to the served config.js.

TEMPLATE="/usr/share/nginx/html/config.js.template"
OUTPUT="/usr/share/nginx/html/config.js"

if [ -f "$TEMPLATE" ]; then
  envsubst '${API_BASE_URL} ${WS_BASE_URL} ${ENVIRONMENT}' < "$TEMPLATE" > "$OUTPUT"
  echo "Runtime config injected: API_BASE_URL=${API_BASE_URL:-<empty>} ENVIRONMENT=${ENVIRONMENT:-development}"
fi

exec nginx -g "daemon off;"
