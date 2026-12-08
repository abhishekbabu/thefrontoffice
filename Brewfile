# System-level tooling for macOS/Linux. Install with `brew bundle`.
# Windows users: see Quick start in README.md (winget).
# Python packages are NOT here — those live in pyproject.toml, pinned by uv.lock.

# Task runner
brew "just"

# Python toolchain — uv provisions the interpreter itself, so Python is not
# installed via brew (pyproject pins requires-python; uv fetches a match).
brew "uv"

# The TypeScript gateway runs on Bun (.bun-version pins the one CI uses).
tap "oven-sh/bun"
brew "oven-sh/bun/bun"
