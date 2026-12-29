.PHONY: build test web-build api-build engine-build taxdata-build deploy-check ci-check

build:
	./scripts/build.sh

test:
	.venv/bin/python -m pytest factory/tests scripts/tests deploy/tests src/api/tests src/api/app src/engine/tests src/taxdata/tests tests -q -n 4

web-build:
	cd src/web && npm ci && npm run build

api-build:
	.venv/bin/python -m pip install --disable-pip-version-check -e ./src/taxdata -e ./src/engine -e ./src/api

engine-build:
	.venv/bin/python -m pip install --disable-pip-version-check -e ./src/taxdata -e ./src/engine

taxdata-build:
	.venv/bin/python -m pip install --disable-pip-version-check -e ./src/taxdata

deploy-check:
	docker compose -f deploy/docker-compose.yml config --quiet

ci-check:
	ruff check . --exclude .venv,.agents
	ruff format --check . --exclude .venv,.agents
	mypy factory scripts src/engine src/api/app src/taxdata deploy/tests src/api/tests src/api/conftest.py
	.venv/bin/python scripts/check_engine_boundary.py
	.venv/bin/python scripts/check_feature_boundary.py
	.venv/bin/python -m pytest factory/tests scripts/tests deploy/tests src/api/tests src/api/app src/engine/tests src/taxdata/tests tests -q -n 4
