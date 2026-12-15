# syntax=docker/dockerfile:1.7
# Frontend image with two targets:
#   dev  : Vite dev server with hot reload (docker-compose.dev.yml)
#   prod : the built SPA served by Nginx, which also terminates TLS and proxies /api to the API
#          (docker-compose.prod.yml, used for both staging and production)

FROM node:22-alpine AS deps
WORKDIR /app
COPY package.json package-lock.json* ./
# `npm ci` when a lock file is committed, `npm install` for the very first build.
RUN if [ -f package-lock.json ]; then npm ci; else npm install; fi

FROM deps AS dev
COPY . .
EXPOSE 5173
CMD ["npm", "run", "dev", "--", "--host", "0.0.0.0"]

FROM deps AS build
COPY . .
# VITE_* values are public and baked into the bundle. Never pass secrets as build args.
ARG VITE_API_BASE_URL=""
ENV VITE_API_BASE_URL=$VITE_API_BASE_URL
RUN npm run build

FROM nginx:1.27-alpine AS prod
# Nginx configuration is bind-mounted at runtime from infrastructure/nginx (see docker-compose.prod.yml),
# so it can be changed without rebuilding the image.
RUN rm -f /etc/nginx/conf.d/default.conf && mkdir -p /etc/nginx/templates
COPY --from=build /app/dist /usr/share/nginx/html
EXPOSE 80 443
HEALTHCHECK --interval=15s --timeout=5s --retries=5 CMD wget -qO- http://127.0.0.1/nginx-health >/dev/null || exit 1
