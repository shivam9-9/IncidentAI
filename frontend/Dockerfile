# ── Stage 1: build ────────────────────────────────────────────────────────────
FROM node:22-alpine AS build
WORKDIR /app

# ARG is injected at build time; bakes VITE_API_BASE_URL into the JS bundle
ARG VITE_API_BASE_URL=/api
ENV VITE_API_BASE_URL=${VITE_API_BASE_URL}

# Install deps first — cached unless package files change
COPY package.json package-lock.json* ./
RUN npm ci --prefer-offline

# Build
COPY . .
RUN npm run build

# ── Stage 2: runtime (nginx) ──────────────────────────────────────────────────
FROM nginx:1.27-alpine
LABEL org.opencontainers.image.title="IncidentAI Frontend"
LABEL org.opencontainers.image.description="React SPA served via Nginx with API proxy"

# Remove default config
RUN rm /etc/nginx/conf.d/default.conf

COPY --from=build /app/dist       /usr/share/nginx/html
COPY             nginx.conf        /etc/nginx/conf.d/default.conf

EXPOSE 80

HEALTHCHECK --interval=30s --timeout=5s --retries=3 \
  CMD wget -qO- http://localhost/ || exit 1
