# ============================================
# PredictRx-AI Frontend - Production Dockerfile
# React + Vite + Nginx + Railway
# ============================================

# --------------------------------------------
# Stage 1: Build React Application
# --------------------------------------------
FROM node:20-alpine AS build

WORKDIR /app

# Install dependencies
COPY package.json package-lock.json ./

RUN npm ci

# Copy application configuration
COPY tsconfig.json tsconfig.app.json tsconfig.node.json ./
COPY vite.config.ts index.html ./
COPY tailwind.config.js postcss.config.js ./

# Copy source files
COPY src/ ./src/
COPY public/ ./public/

# --------------------------------------------
# Production Environment Variables
# --------------------------------------------

ARG VITE_API_BASE_URL=https://backend-production-419f3d64.up.railway.app

ARG VITE_ENABLE_MOCK_FALLBACK=false

ARG VITE_MOCK_LATENCY_MS=1000

ENV VITE_API_BASE_URL=${VITE_API_BASE_URL}

ENV VITE_ENABLE_MOCK_FALLBACK=${VITE_ENABLE_MOCK_FALLBACK}

ENV VITE_MOCK_LATENCY_MS=${VITE_MOCK_LATENCY_MS}

# Build production assets
RUN npm run build

# --------------------------------------------
# Stage 2: Nginx Production Server
# --------------------------------------------
FROM nginx:alpine

# Remove default Nginx configuration
RUN rm -f /etc/nginx/conf.d/default.conf

# Copy production build
COPY --from=build /app/dist /usr/share/nginx/html

# Copy custom Nginx configuration
COPY nginx.conf /etc/nginx/conf.d/default.conf

# Railway uses port 80
EXPOSE 80

# Health check
HEALTHCHECK --interval=30s \
    --timeout=5s \
    --start-period=10s \
    --retries=3 \
    CMD wget -q --spider http://127.0.0.1:80/health || exit 1

# Start Nginx
CMD ["nginx", "-g", "daemon off;"]
