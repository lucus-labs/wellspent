#!/usr/bin/env sh
set -eu

cd "$(dirname "$0")/.."

if [ ! -d .venv ]; then
  python3 -m venv .venv
fi

.venv/bin/python -m pip install --disable-pip-version-check --upgrade pip setuptools wheel
.venv/bin/python -m pip install --disable-pip-version-check -r requirements.lock
.venv/bin/python -m pip install --disable-pip-version-check --no-deps \
  -e ./api -e ./engine -e ./taxdata

echo "Building web..."
(cd web && npm ci && npm run build)

echo "Python dependencies..."
.venv/bin/python -m pip check

echo "Linting Python..."
.venv/bin/ruff check . --exclude .venv
.venv/bin/ruff format --check . --exclude .venv

echo "Type checking Python..."
.venv/bin/mypy engine/src api/app taxdata/taxdata tests

echo "Checking engine boundary..."
.venv/bin/python scripts/check_engine_boundary.py

echo "Running tests..."
.venv/bin/python -m pytest tests -q

echo "Checking deployment configuration..."
docker compose -f deploy/docker-compose.yml config >/dev/null

echo "Build complete."
