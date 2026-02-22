# Stage 1: Build the React application
FROM node:20-alpine AS build-stage

WORKDIR /app

# Install dependencies
COPY package*.json ./
RUN npm ci

# Copy source and build
COPY . .
RUN npm run build

# Stage 2: Serve with Nginx
FROM nginx:1.27-alpine

# Copy build artifacts from stage 1
COPY --from=build-stage /app/dist /usr/share/nginx/html

# Copy config template for runtime envsubst
COPY config.js.template /usr/share/nginx/html/config.js.template

# Copy our custom production nginx config
COPY nginx.conf /etc/nginx/nginx.conf

# Copy entrypoint script
COPY docker-entrypoint.sh /docker-entrypoint.sh

# Metadata
LABEL project="chetak"
LABEL layer="frontend"

RUN sed -i 's/\r$//' /docker-entrypoint.sh && \
    chmod +x /docker-entrypoint.sh && \
    chown -R nginx:nginx /usr/share/nginx/html && \
    chown -R nginx:nginx /var/cache/nginx && \
    chown -R nginx:nginx /var/log/nginx && \
    touch /var/run/nginx.pid && \
    chown -R nginx:nginx /var/run/nginx.pid

# Default env vars (override at runtime via docker run -e or docker-compose)
ENV API_BASE_URL="" \
    WS_BASE_URL="" \
    ENVIRONMENT="production"

USER nginx

EXPOSE 80

ENTRYPOINT ["/docker-entrypoint.sh"]
