# syntax=docker/dockerfile:1.7
FROM node:22-slim AS build

WORKDIR /app

ARG VITE_APP_VERSION
ENV VITE_APP_VERSION=$VITE_APP_VERSION

COPY package.json package-lock.json .npmrc ./
RUN npm ci

COPY . .
# LuxForge fork, sign-in hook 15 (LUXFORGE.md): with VITE_AUTH_MODE=luxforge the Foundations
# sign-in is built in. @luxforge/framework is built from a pinned Foundry commit
# (LUXFORGE_FOUNDRY_REF), reading the repository with the build secret GITHUB_TOKEN, and installed
# without touching package.json or the lock. Unset, the image is upstream's.
ARG VITE_AUTH_MODE=""
ARG LUXFORGE_FOUNDRY_REF=""
ENV VITE_AUTH_MODE=$VITE_AUTH_MODE
RUN --mount=type=secret,id=GITHUB_TOKEN,required=false \
    if [ "$VITE_AUTH_MODE" = "luxforge" ]; then \
      set -eu; \
      case "$LUXFORGE_FOUNDRY_REF" in ""|*[!0-9a-f]*) echo "LUXFORGE_FOUNDRY_REF must be a Foundry commit" >&2; exit 1;; esac; \
      apt-get update && apt-get install -y --no-install-recommends git ca-certificates && rm -rf /var/lib/apt/lists/*; \
      token="$(cat /run/secrets/GITHUB_TOKEN 2>/dev/null || true)"; \
      git init -q /tmp/foundry && cd /tmp/foundry; \
      git -c "http.extraHeader=Authorization: Basic $(printf 'x-access-token:%s' "$token" | base64 -w0)" \
        fetch -q --depth 1 https://github.com/LuxForge-ltd/foundry "$LUXFORGE_FOUNDRY_REF"; \
      git checkout -q FETCH_HEAD; \
      npm ci --ignore-scripts --no-audit --no-fund && npm run build --workspace @luxforge/framework; \
      mkdir -p /tmp/luxforge-pack && cd packages/framework && npm pack --pack-destination /tmp/luxforge-pack >/dev/null; \
      cd /app && npm install --no-save --ignore-scripts --no-audit --no-fund /tmp/luxforge-pack/luxforge-framework-*.tgz; \
      rm -rf /tmp/foundry /tmp/luxforge-pack; \
      npx tsc -p luxforge; \
    fi
RUN npm run build

# Serve with nginx
FROM nginxinc/nginx-unprivileged:alpine

COPY --from=build /app/dist /usr/share/nginx/html
COPY default.conf.template /etc/nginx/templates/default.conf.template

# Have the image derive the DNS resolver from /etc/resolv.conf, so the same
# image proxies to the backend on Docker, Podman, Kubernetes and Railway with
# no per-platform configuration. 19-resolver.envsh turns that into
# NGINX_RESOLVER (with a Docker fallback) for the config template; setting
# NGINX_RESOLVER explicitly still overrides both.
ENV NGINX_ENTRYPOINT_LOCAL_RESOLVERS=1
COPY --chmod=755 docker-entrypoint.d/19-resolver.envsh /docker-entrypoint.d/

EXPOSE 8080
