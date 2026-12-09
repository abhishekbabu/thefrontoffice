# Recipes shell out only to `uv`, which resolves the project venv on every
# platform — no .venv/bin vs .venv\Scripts split, no bash dependency.
set windows-shell := ["powershell.exe", "-NoLogo", "-Command"]

# List available recipes
default:
    @just --list

# ============================================================================
# Setup
# ============================================================================

# Create the venv and install the exact locked dependencies + git hooks
install:
    uv sync
    uv run pre-commit install
    @echo "Ready. Copy .env.template to .env and fill in your credentials."

# Re-resolve the lockfile after changing dependencies in pyproject.toml
lock:
    uv lock
    uv sync

# Verify the environment matches uv.lock exactly, without modifying either
verify-lock:
    uv lock --check
    uv sync --locked --dry-run

# ============================================================================
# Quality
# ============================================================================

# Run every check: lint, format, types, tests, coverage floor, agent docs
check: lint typecheck check-agents coverage-gate
    @echo "All checks passed."

# Lint and auto-fix, then format
fmt:
    uv run ruff check src/ tests/ scripts/ --fix
    uv run ruff format src/ tests/ scripts/

# Lint without fixing — fails on any finding
lint:
    uv run ruff check src/ tests/ scripts/
    uv run ruff format --check src/ tests/ scripts/

# Serve the real app on its own port (:8100), for inspecting the UI
preview *args: web-build
    uv run python scripts/preview.py {{ args }}

# Screenshot every view into web/.shots (starts and stops its own preview)
shots *args: web-build
    cd web && node scripts/shoot.mjs {{ args }}

# Render the home-screen icons into web/public/icons from web/public/favicon.svg
web-icons:
    cd web && node scripts/icons.mjs

# Authorize this machine with Yahoo (opens a browser); --force replaces the token
yahoo-login *args:
    uv run python scripts/yahoo_login.py {{ args }}

# Save YAHOO_SESSION_COOKIE from the Yahoo session in Ardia; --app names the running app's URL
yahoo-cookie *args:
    uv run python scripts/yahoo_cookie.py {{ args }}

# Search the settings that shape players' ranges, holding out the last week (reads the live league)
tune *args:
    uv run python scripts/tune.py {{ args }}

# Score the win-probability simulation on weeks already played (reads the live league)
backtest *args:
    uv run python scripts/backtest.py {{ args }}

# Fit basketball's category odds on last season and check them on this one (reads Sleeper, no login)
calibrate-nba:
    uv run python scripts/calibrate_nba.py

# Report what this machine is configured for, and flag typo'd .env keys
doctor:
    uv run python scripts/doctor.py

# Verify AGENTS.md symlinks, length limits and skill frontmatter
check-agents:
    uv run python scripts/check_agent_docs.py

# Type check
typecheck:
    uv run pyrefly check

# Run the hermetic test suite
test *args:
    uv run pytest {{args}}

# Test suite with a coverage report
coverage:
    uv run pytest --cov --cov-report=term-missing

# Fail if coverage drops below the agreed floor
coverage-gate:
    uv run pytest --cov --cov-report=term-missing --cov-fail-under=95

# Run the tests that hit live APIs (needs credentials)
test-integration:
    uv run pytest -m integration

# Run all hooks against every file, as pre-commit would
hooks:
    uv run pre-commit run --all-files

# ============================================================================
# Run
# ============================================================================

# Start the interactive CLI
run:
    uv run python -m thefrontoffice

# Build the UI and serve everything from one process (http://localhost:8000, or the next free port; PORT in .env changes it)
ui: web-build
    uv run python -m thefrontoffice.adapters.inbound.web.api

# Build the image and run it in the background on 127.0.0.1:8000 (FO_PORT moves it), keeping its data in a volume
container:
    docker compose up -d --build

# The same, served to your tailnet over HTTPS by a Tailscale sidecar (TS_AUTHKEY in the shell for its first login)
container-tailnet:
    docker compose --profile tailscale up -d --build

# Stop the container and its sidecar; the volumes, and so the data and the tailnet login, stay
container-down:
    docker compose --profile tailscale down

# API only, reloading on change, on PORT exactly. Pair with `just web` in a second terminal.
api:
    uv run python -m thefrontoffice.adapters.inbound.web.api --reload

# UI dev server with hot reload (http://localhost:5173), proxying /api to `just api`
web:
    cd web && pnpm dev

# Install front-end dependencies
web-install:
    cd web && pnpm install

# Compile the UI into web/dist, which `ui` then serves
web-build: web-install
    cd web && pnpm build

# Lint the front end. From inside web/, because corepack picks the pnpm
# version from the directory it starts in: from the repo root, which pins
# none, it runs its own default, and a newer major refuses web/'s pin outright.
lint-web:
    cd web && pnpm lint

# Regenerate the UI's API types from the server's OpenAPI schema
api-types:
    cd web && node scripts/api-types.mjs

# Write the Python models' shapes the contract (@fo/api) is held to, after changing a model
contract-shapes:
    uv run python scripts/openapi.py --shapes

# Record the Python app's answer to every GET for @fo/api to decode (--source: the checkout whose caches to read)
record-goldens *args:
    uv run python scripts/record_goldens.py {{ args }}

# Lint and typecheck (one Oxlint pass), test and build the front end — this is what CI runs
check-web: web-install lint-web
    # The generated API types must match the server: a model changed in
    # Python and not regenerated fails here, not as an undefined at runtime.
    cd web && node scripts/api-types.mjs --check
    cd web && pnpm test
    # Builds because the bundle budget is checked by the build (a Vite plugin)
    # and nothing else. Without this the recipe passes on a change CI then rejects.
    cd web && pnpm build

# Pin the UI's Effect UI snapshot to an Effect-TS/ui commit, the newest published one on main by default
bump-effect-ui *args:
    uv run python scripts/bump_effect_ui.py {{ args }}

# The built UI in a real Chromium, and its phone checks in WebKit as an iPhone, its API answered from fixtures (web/browser/)
test-web-browser: web-build
    cd web && pnpm exec playwright test -c browser/playwright.config.ts

# ============================================================================
# The TypeScript gateway (packages/, apps/): Bun serves it, Node tests it
# ============================================================================

# Install the whole pnpm workspace: the UI and the TypeScript server
server-install:
    pnpm install

# Lint, type check, test and hold the 95% coverage floor — what CI runs
check-server: server-install
    pnpm run check:server

# The gateway on Bun (:8100, FO_GATEWAY_PORT moves it), proxying what it has not ported to FO_PYTHON_URL (:8000)
gateway:
    bun apps/server/src/Main.ts

# Boot the gateway, ask /api/health and stop it
gateway-smoke:
    bun scripts/gateway_smoke.ts

# ============================================================================
# Housekeeping
# ============================================================================

# Delete caches and build artefacts (leaves .env and auth tokens alone)
clean:
    uv run python scripts/clean.py

# Delete the cached platform responses so the next run refetches
clean-data:
    uv run python scripts/clean.py --data-only
