#!/usr/bin/env sh
set -eu

cd "$(dirname "$0")/.."

warn_about_node_version() {
  wanted=$(cat .nvmrc)
  found=$(node --version 2>/dev/null || echo "none")
  case "$found." in
    "v$wanted."*) ;;
    *) echo "Warning: this repository uses Node $wanted, but found $found. CI may give a different result." >&2 ;;
  esac
}

warn_about_node_version

if [ ! -d .venv ]; then
  python3 -m venv .venv
fi

.venv/bin/python -m pip install --disable-pip-version-check --upgrade pip setuptools wheel
.venv/bin/python -m pip install --disable-pip-version-check -r requirements.lock
.venv/bin/python -m pip install --disable-pip-version-check --no-deps \
  -e ./src/api -e ./src/engine -e ./src/taxdata

echo "Building web..."
(cd src/web && npm ci && npm run build)

echo "Testing web..."
(cd src/web && npm run test:run)

echo "Python dependencies..."
.venv/bin/python -m pip check

echo "Linting Python..."
.venv/bin/ruff check . --exclude .venv,.agents
.venv/bin/ruff format --check . --exclude .venv,.agents

echo "Type checking Python..."
.venv/bin/mypy factory scripts src/engine src/api/app src/taxdata deploy/tests src/api/tests src/api/conftest.py

echo "Checking engine boundary..."
.venv/bin/python scripts/check_engine_boundary.py

echo "Checking feature boundary..."
.venv/bin/python scripts/check_feature_boundary.py

echo "Running tests..."
.venv/bin/python -m pytest factory/tests scripts/tests deploy/tests src/api/tests src/api/app src/engine/tests src/taxdata/tests tests -q -n 4

echo "Checking deployment configuration..."
docker compose -f deploy/docker-compose.yml config >/dev/null

echo "Build complete."
# Repeated here because the first warning has scrolled away by now.
warn_about_node_version
