# ── Stage 1: Build Frontend Assets ──
FROM node:22-alpine AS build

WORKDIR /app

# Install dependencies with lockfile guarantee
COPY package.json package-lock.json ./
RUN npm ci

# Copy source assets and configuration
COPY . .

# Build optimized production bundle
RUN npm run build


# ── Stage 2: Serve with Nginx ──
FROM nginx:alpine AS runtime

# Copy custom Nginx configuration with reverse proxy & SPA routing
COPY nginx.conf /etc/nginx/conf.d/default.conf

# Copy compiled static assets from build stage
COPY --from=build /app/dist /usr/share/nginx/html

# Container Health Check
HEALTHCHECK --interval=30s --timeout=5s --start-period=5s --retries=3 \
    CMD wget -q -O /dev/null http://localhost/ || exit 1

EXPOSE 80

CMD ["nginx", "-g", "daemon off;"]
