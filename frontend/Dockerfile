# Same Node version and locked dependencies in every environment.
FROM node:26-alpine AS base
WORKDIR /srv/frontend
COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund

# Source is bind-mounted; `npm install` keeps the node_modules volume in step with package.json.
FROM base AS dev
CMD ["sh", "-c", "npm install --no-audit --no-fund && npm run dev"]

FROM base AS build
COPY . .
RUN npm run build

# Caddy serves the built UI and proxies /api to the API container.
FROM caddy:2.11-alpine AS prod
COPY Caddyfile /etc/caddy/Caddyfile
COPY --from=build /srv/frontend/dist /srv/www
