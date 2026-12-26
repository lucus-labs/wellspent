.PHONY: build test web-build api-build engine-build taxdata-build deploy-check ci-check

build:
	./scripts/build.sh

test:
	.venv/bin/python -m pytest tests -q

web-build:
	cd web && npm ci && npm run build

api-build:
	.venv/bin/python -m pip install --disable-pip-version-check -e ./api

engine-build:
	.venv/bin/python -m pip install --disable-pip-version-check -e ./engine

taxdata-build:
	.venv/bin/python -m pip install --disable-pip-version-check -e ./taxdata

deploy-check:
	docker compose -f deploy/docker-compose.yml config

ci-check:
	ruff check . --exclude .venv
	ruff format --check . --exclude .venv
	mypy engine/src api/app taxdata/taxdata tests
	.venv/bin/python scripts/check_engine_boundary.py
	.venv/bin/python -m pytest tests -q
