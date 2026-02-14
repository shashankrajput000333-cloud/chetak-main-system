# Stage 1: Build the React application
FROM node:20-alpine AS build-stage

WORKDIR /app

# Install dependencies
COPY package*.json ./
RUN npm install

# Copy source and build
COPY . .
RUN npm run build

# Stage 2: Serve with Nginx
FROM nginx:stable-alpine

# Copy build artifacts from stage 1
COPY --from=build-stage /app/dist /usr/share/nginx/html

# Copy our custom production nginx config
COPY nginx.conf /etc/nginx/nginx.conf

# Metadata
LABEL project="chetak"
LABEL layer="frontend"

EXPOSE 80

CMD ["nginx", "-g", "daemon off;"]
