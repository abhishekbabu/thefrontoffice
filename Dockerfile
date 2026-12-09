# The app on one always-on box: the gateway (Bun) on :8000 serving the built UI
# and the API, the Python app behind it on 127.0.0.1:8001, both started and
# stopped together by scripts/serve.ts. Everything they keep (caches, answers,
# item state, Yahoo token, a saved .env) is on the volume at /data. Reach it
# privately (compose.yaml's Tailscale sidecar), never on an open port.
# `just container` builds and runs it.

# ── the UI and the gateway's packages ───────────────────────────────────────
FROM node:24-slim AS web
WORKDIR /repo
# pnpm at the version package.json pins, through corepack.
RUN corepack enable
# The whole workspace's manifests, which the lockfile describes.
COPY package.json pnpm-lock.yaml pnpm-workspace.yaml tsconfig.base.json ./
COPY web/package.json web/
COPY packages/ packages/
COPY apps/ apps/
RUN --mount=type=cache,id=pnpm,target=/root/.local/share/pnpm/store \
    pnpm install --frozen-lockfile --filter front-office-web --filter "@fo/server..."
COPY web/ web/
RUN pnpm --dir web build
# The gateway's runtime dependencies alone.
RUN --mount=type=cache,id=pnpm,target=/root/.local/share/pnpm/store \
    rm -rf node_modules web/node_modules packages/*/node_modules apps/*/node_modules \
    && pnpm install --frozen-lockfile --prod --filter "@fo/server..."

# ── the Python environment ──────────────────────────────────────────────────
FROM python:3.15-slim AS python
COPY --from=ghcr.io/astral-sh/uv:0.13.7 /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    UV_PYTHON=/usr/local/bin/python3
WORKDIR /app
# Dependencies first, so a source change reuses this layer.
COPY pyproject.toml uv.lock ./
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-dev --no-install-project
# Editable, as in development: settings resolve the repo root (web/dist, .env) from the source's own path.
COPY README.md ./
COPY src/ src/
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-dev

# ── what runs ───────────────────────────────────────────────────────────────
FROM python:3.15-slim
COPY --from=oven/bun:1.3.14-slim /usr/local/bin/bun /usr/local/bin/bun
RUN useradd --create-home --uid 10001 app \
    && mkdir /data \
    && chown app:app /data
WORKDIR /app
COPY --from=python /app /app
COPY --from=web /repo/web/dist web/dist
COPY --from=web /repo/node_modules node_modules
COPY --from=web /repo/packages packages
COPY --from=web /repo/apps apps
COPY package.json tsconfig.base.json ./
COPY scripts/serve.ts scripts/
# Every path the app keeps sits on the volume. `.env` is linked there too, so the
# Settings page saves to it and a restart keeps it; a variable set in the
# environment (a platform secret) still wins over it.
RUN ln -s /data/.env /app/.env
ENV PATH=/app/.venv/bin:$PATH \
    PYTHONUNBUFFERED=1 \
    YAHOO_TOKEN_FILE=/data/.yahoofantasy \
    YAHOO_CACHE_DIR=/data/.yahoo_cache \
    SLEEPER_CACHE_DIR=/data/.sleeper_cache \
    FPL_CACHE_DIR=/data/.fpl_cache \
    ESPN_CACHE_DIR=/data/.espn_cache \
    ANSWER_CACHE_DIR=/data/.answer_cache \
    ITEM_STATE_DIR=/data/.item_state \
    LOGFIRE_ENVIRONMENT=container \
    # The gateway on every interface inside the container (what reaches it is the
    # publisher's choice: compose.yaml's localhost and the tailnet); Python on
    # loopback only, from the venv on PATH rather than through uv.
    PORT=8000 \
    FO_PYTHON_PORT=8001 \
    FO_GATEWAY_HOST=0.0.0.0 \
    FO_PYTHON_RUNNER=""
USER app
VOLUME ["/data"]
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=30s --retries=3 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/capabilities', timeout=4)"]
CMD ["bun", "scripts/serve.ts"]
